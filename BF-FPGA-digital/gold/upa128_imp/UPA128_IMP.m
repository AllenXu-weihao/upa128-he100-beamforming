%% UPA128_IMP: optimized FPGA-fixed-point scheduler for a 16-by-8 UPA
% This file is derived from UPA128.m. It keeps the same deterministic
% channel, 8-bit channel quantizer, ternary 1-bit codebook and payload
% synthesis. Only Stage 2 is replaced and benchmarked against the original
% divider-based reference scheduler on exactly the same power matrix.
%
% Stage-2 changes:
%   1) incremental column sums for every one-user swap;
%   2) one stable per-user power ordering and streaming candidate scans;
%   3) strict (lossless) ratio and assignment upper bounds;
%   4) no materialized K-by-Nc SLNR matrix;
%   5) no division in scheduling: fractions are compared by exact
%      multiword cross-products and scored by a leading-one/log2 ROM model.

clearvars; close all; clc;

%% ---------------- Configuration ----------------
Nh = 16; Nv = 8; Nt = Nh*Nv; Nc = Nt;
B = 16; K = 8; Nsym = 128;
Alpha = 0.95;
minRelativeBeamPower = 0.25;
SwapPass = 1;

channelBits = 8;
gainFracBits = 15;
powerDropBits = 16;
slnrBits = 32;
slnrFracBits = 12;
scoreFracBits = 20;       % fixed-point objective word
logLutBits = 10;          % 1024-entry FPGA ROM for log2 mantissas
benchmarkRepeats = 10;
approxBenchmarkRepeats = 3;

fc = 3.5e9; BW = 20e6; NFdB = 9; PtxdBm = 30;
PtxW = 10^((PtxdBm-30)/10); PstreamW = PtxW/K;
noiseDbm = -174 + 10*log10(BW) + NFdB;
noiseW = 10^((noiseDbm-30)/10);
channelCfg = struct('hBS',20,'elementExponent',1, ...
    'losMask',logical([0 1 1 1 0 1 0 1 1 0 1 1 1 0 1 1]));

userPositions = [ ...
     35,  -42,  0.0; 50,   20,  0.0; 65,  -55,  0.0; 78,    5,  0.0; ...
     92,   90,  0.0; 110,-120,  0.0; 125, -20,  0.0; 140,  55,  0.0; ...
    158, -105,  0.0; 172,  10,  0.0; 192, 150,  0.0; 215,-145,  0.0; ...
     58,   -5,  4.0; 98,   35,  7.0; 150, -50, 11.0; 205, 95, 15.0];
bsPosition = [0,0,channelCfg.hBS];

assert(Nh==16 && Nv==8 && Nt==128 && Nc==128 && channelBits==8);
scriptPath = mfilename('fullpath');
if isempty(scriptPath), workDir=pwd; else, workDir=fileparts(scriptPath); end
cacheFile = fullfile(workDir,'128UPA_ADCB_cache.mat');

%% ---------------- UPA and ternary 1-bit codebook ----------------
hIndex = ((0:Nh-1)-(Nh-1)/2).';
vIndex = ((0:Nv-1)-(Nv-1)/2).';
[ih,iv] = ndgrid(hIndex,vIndex);
arrayPosLambda = [zeros(Nt,1),0.5*ih(:),0.5*iv(:)];
uH = -1 + 2*(0:Nh-1)/Nh;
uV = -1 + 2*(0:Nv-1)/Nv;
Dh = exp(-1j*pi*hIndex*uH); Dv = exp(-1j*pi*vIndex*uV);
DFT2D = kron(Dv,Dh);
[uHg,uVg] = ndgrid(uH,uV);
DFTdirect = exp(-1j*pi*(ih(:)*uHg(:).' + iv(:)*uVg(:).'));
assert(norm(DFT2D-DFTdirect,'fro')/norm(DFTdirect,'fro') < 1e-12);

fitCfg = struct('Nh',Nh,'Nv',Nv,'observationAxis',41,'gamma',0.1, ...
    'rho',20,'lambda',1,'maxIter',30,'tol',1e-6,'mu0',1, ...
    'backtrack',2,'elementExponent',channelCfg.elementExponent, ...
    'algorithmVersion',1);
useCache = false;
if exist(cacheFile,'file')==2
    cached = load(cacheFile,'fitCfgSaved','codebook1bit','fitInfo');
    useCache = isfield(cached,'fitCfgSaved') && isequal(cached.fitCfgSaved,fitCfg) ...
        && isfield(cached,'codebook1bit') && isequal(size(cached.codebook1bit),[Nt,Nc]);
end
if useCache
    codebook1bit=cached.codebook1bit; fitInfo=cached.fitInfo;
else
    obsAxis=linspace(-0.98,0.98,fitCfg.observationAxis);
    [obsH,obsV]=ndgrid(obsAxis,obsAxis);
    visibleObs=obsH.^2+obsV.^2<1;
    obsH=obsH(visibleObs).'; obsV=obsV(visibleObs).';
    elementField=sqrt(max(1-obsH.^2-obsV.^2,0)).^fitCfg.elementExponent;
    observation=exp(-1j*pi*(ih(:)*obsH+iv(:)*obsV))/sqrt(Nt);
    observation=observation.*elementField;
    [codebook1bit,fitInfo]=fit_proposed_1bit_codebook(observation,DFT2D,fitCfg);
    fitCfgSaved=fitCfg;
    save(cacheFile,'fitCfgSaved','codebook1bit','fitInfo','-v7');
end
assert(all(ismember(real(codebook1bit(:)),[-1,0,1])));
assert(all(ismember(imag(codebook1bit(:)),[-1,0,1])));
codebookReal=int8(real(codebook1bit)); codebookImag=int8(imag(codebook1bit));
codeEnergy=uint16(sum(double(codebookReal).^2+double(codebookImag).^2,1));
columnGainQ15=uint16(round((1./sqrt(double(codeEnergy)))*2^gainFracBits));
visibleCodes=find(uHg(:).^2+uVg(:).^2<1-1e-12);

%% ---------------- Deterministic channel and fixed-point query ----------------
[channelFloat,channelInfo]=deterministic_special_upa_channel( ...
    userPositions,bsPosition,arrayPosLambda,fc,channelCfg);
[channelQ8Real,channelQ8Imag,channelScale]=quantize_channel_q8(channelFloat);
[macReal,macImag]=ternary_complex_mac( ...
    channelQ8Real,channelQ8Imag,codebookReal,codebookImag);
[beamPowerQ,normalizedResponseRealQ15,normalizedResponseImagQ15]= ...
    normalized_power_fixed(macReal,macImag,columnGainQ15,powerDropBits);
noisePowerQ=uint64(max(1,round((noiseW/PstreamW)/max(channelScale^2,realmin) ...
    *2^(2*gainFracBits-powerDropBits))));
powerVisible=beamPowerQ(:,visibleCodes);

%% ---------------- Stage-2 baseline and improved implementation ----------------
% Warm up MATLAB JIT before measuring scheduler-only wall time.
[baseUsers,baseLocalCodes,baseScore,baseMetricQ]=fixed_slnr_swap_select_ref( ...
    powerVisible,K,Alpha,noisePowerQ,SwapPass,slnrBits,slnrFracBits,minRelativeBeamPower);
[impUsers,impLocalCodes,impScoreQ,impFractions,impStats]= ...
    fixed_slnr_swap_select_imp(powerVisible,K,Alpha,noisePowerQ,SwapPass, ...
    minRelativeBeamPower,scoreFracBits,logLutBits);

baseTimes=zeros(benchmarkRepeats,1); impTimes=zeros(benchmarkRepeats,1);
for repeat=1:benchmarkRepeats
    timer=tic;
    fixed_slnr_swap_select_ref(powerVisible,K,Alpha,noisePowerQ,SwapPass, ...
        slnrBits,slnrFracBits,minRelativeBeamPower);
    baseTimes(repeat)=toc(timer);
    timer=tic;
    fixed_slnr_swap_select_imp(powerVisible,K,Alpha,noisePowerQ,SwapPass, ...
        minRelativeBeamPower,scoreFracBits,logLutBits);
    impTimes(repeat)=toc(timer);
end
baseTime=median(baseTimes); impTime=median(impTimes);

baseCodes=visibleCodes(baseLocalCodes);
impCodes=visibleCodes(impLocalCodes);
basePrecoder=normalized_precoder(codebookReal,codebookImag,codeEnergy,baseCodes);
impPrecoder=normalized_precoder(codebookReal,codebookImag,codeEnergy,impCodes);
baseSumRate=calculate_sum_rate(channelFloat(baseUsers,:),basePrecoder,noiseW,PstreamW);
impSumRate=calculate_sum_rate(channelFloat(impUsers,:),impPrecoder,noiseW,PstreamW);

% Continue payload synthesis with the improved scheduler output.
selectedUsers=impUsers; selectedCodes=impCodes; precoder=impPrecoder;
[payloadReal,payloadImag]=deterministic_qpsk(K,Nsym);
[antennaRealQ15,antennaImagQ15]=ternary_payload_synthesis( ...
    codebookReal(:,selectedCodes),codebookImag(:,selectedCodes), ...
    payloadReal,payloadImag,columnGainQ15(selectedCodes));

sameUsers=isequal(baseUsers,impUsers);
sameCodes=isequal(baseCodes,impCodes);
speedup=baseTime/impTime;
comparisonTable=table( ...
    ["Original divider";"UPA128_IMP"], ...
    [baseSumRate;impSumRate],[baseTime;impTime], ...
    [1;speedup],[impStats.referenceDivisions;impStats.divisions], ...
    'VariableNames',{'Scheduler','SumRate_bit_s_Hz','MedianRuntime_s', ...
    'RuntimeSpeedup','SchedulingDivisions'});
disp(comparisonTable);

fprintf('\n=== UPA128_IMP fixed-point scheduler comparison ===\n');
fprintf('Same deterministic 16x8 UPA, Q8 channel and ternary codebook.\n');
fprintf('Original: rate %.6f bit/s/Hz, median Stage-2 time %.6f s.\n', ...
    baseSumRate,baseTime);
fprintf('Improved: rate %.6f bit/s/Hz, median Stage-2 time %.6f s.\n', ...
    impSumRate,impTime);
fprintf('MATLAB scheduler speedup: %.3fx (%d repetitions).\n',speedup,benchmarkRepeats);
fprintf('Selected users equal: %d; selected codewords equal: %d.\n',sameUsers,sameCodes);
fprintf('Divisions: %d -> %d; full assignments: %d -> %d; bound-pruned trials: %d.\n', ...
    impStats.referenceDivisions,impStats.divisions,impStats.referenceAssignments, ...
    impStats.assignmentsEvaluated,impStats.assignmentBoundPrunes);
fprintf('Streamed candidates: %d; exact cross-product comparisons: %d.\n', ...
    impStats.candidatesVisited,impStats.ratioComparisons);

%% ---------------- Approximate Top-C / reduced-swap sweep ----------------
% C is the per-user beam-power list depth. M is the number of strongest
% currently unselected users tested at each swap position. C>=K guarantees
% that the uniqueness fallback always has enough stored candidates.
topCGrid=[8,12,16,24,32];
swapCandidateGrid=[1,2,3,4];
numberApprox=numel(topCGrid)*numel(swapCandidateGrid);
approxC=zeros(numberApprox,1); approxM=zeros(numberApprox,1);
approxRate=zeros(numberApprox,1); approxLoss=zeros(numberApprox,1);
approxTime=zeros(numberApprox,1); approxAssignments=zeros(numberApprox,1);
approxPrunes=zeros(numberApprox,1); approxVisited=zeros(numberApprox,1);
approxComparisons=zeros(numberApprox,1); approxUsers=cell(numberApprox,1); approxCodes=cell(numberApprox,1);
row=0;
for cIndex=1:numel(topCGrid)
    for mIndex=1:numel(swapCandidateGrid)
        row=row+1; topC=topCGrid(cIndex); maxSwapCandidates=swapCandidateGrid(mIndex);
        [trialUsers,trialLocalCodes,~,~,trialStats]=fixed_slnr_swap_select_approx( ...
            powerVisible,K,Alpha,noisePowerQ,SwapPass,minRelativeBeamPower, ...
            scoreFracBits,logLutBits,topC,maxSwapCandidates);
        trialCodes=visibleCodes(trialLocalCodes);
        trialPrecoder=normalized_precoder(codebookReal,codebookImag,codeEnergy,trialCodes);
        trialRate=calculate_sum_rate(channelFloat(trialUsers,:),trialPrecoder,noiseW,PstreamW);
        timings=zeros(approxBenchmarkRepeats,1);
        for repeat=1:approxBenchmarkRepeats
            timer=tic;
            fixed_slnr_swap_select_approx(powerVisible,K,Alpha,noisePowerQ, ...
                SwapPass,minRelativeBeamPower,scoreFracBits,logLutBits,topC,maxSwapCandidates);
            timings(repeat)=toc(timer);
        end
        approxC(row)=topC; approxM(row)=maxSwapCandidates; approxRate(row)=trialRate;
        approxLoss(row)=max(0,100*(impSumRate-trialRate)/impSumRate);
        approxTime(row)=median(timings); approxAssignments(row)=trialStats.assignmentsEvaluated;
        approxPrunes(row)=trialStats.assignmentBoundPrunes;
        approxVisited(row)=trialStats.candidatesVisited+trialStats.boundCandidatesVisited;
        approxComparisons(row)=trialStats.ratioComparisons;
        approxUsers{row}=trialUsers; approxCodes{row}=trialCodes;
    end
end
approxSweep=table(approxC,approxM,approxRate,approxLoss,approxTime, ...
    baseTime./approxTime,approxAssignments,approxPrunes,approxVisited,approxComparisons, ...
    'VariableNames',{'TopC','SwapCandidatesM','SumRate_bit_s_Hz','RateLoss_percent', ...
    'MedianRuntime_s','SpeedupVsOriginal','FullAssignments','BoundPrunedTrials', ...
    'CandidateVisits','CrossProductComparisons'});
feasible=find(approxLoss<5-1e-12);
assert(~isempty(feasible),'No tested approximate configuration satisfies the 5%% rate-loss limit.');
% Prefer the least candidate work. Break ties by runtime, then rate loss.
ranking=[approxVisited(feasible),approxComparisons(feasible),approxTime(feasible),approxLoss(feasible)];
[~,rankOrder]=sortrows(ranking,[1 2 3 4]); bestApproxRow=feasible(rankOrder(1));
bestTopC=approxC(bestApproxRow); bestM=approxM(bestApproxRow);
bestApproxUsers=approxUsers{bestApproxRow}; bestApproxCodes=approxCodes{bestApproxRow};
bestApproxRate=approxRate(bestApproxRow); bestApproxLoss=approxLoss(bestApproxRow);
bestApproxTime=approxTime(bestApproxRow);
[~,~,~,~,bestApproxStats]=fixed_slnr_swap_select_approx( ...
    powerVisible,K,Alpha,noisePowerQ,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits,bestTopC,bestM);

fprintf('\n=== Approximate scheduler sweep (special sample) ===\n');
disp(sortrows(approxSweep,{'CandidateVisits','CrossProductComparisons'}));
fprintf('Selected approximate setting: Top-C=%d, M=%d.\n',bestTopC,bestM);
fprintf('Rate %.6f bit/s/Hz, loss %.4f%%, MATLAB time %.6f s, speedup %.3fx.\n', ...
    bestApproxRate,bestApproxLoss,bestApproxTime,baseTime/bestApproxTime);

%% ---------------- 16-bit power-matrix storage experiment ----------------
powerWordBits=16;
powerMaximum=max(powerVisible(:));
activePowerBits=max(1,ceil(log2(double(powerMaximum)+1)));
adaptivePowerShift=max(0,activePowerBits-powerWordBits); % 34 -> 16: shift 18
guaranteedPowerBits=36;                                  % analytical bound
fixedPowerShift=max(0,guaranteedPowerBits-powerWordBits);% 36 -> 16: shift 20

% The 16-bit word is an unsigned mantissa. Reconstructed values retain the
% original Q14 scale, while the one shared exponent is only wiring/shift.
[adaptiveP16,adaptiveReconstructed,adaptiveQInfo]=quantize_power_matrix_u16( ...
    powerVisible,powerWordBits,adaptivePowerShift);
adaptiveP16u64=uint64(adaptiveP16); % zero extension outside timed MATLAB calls
[fixedP16,fixedReconstructed,fixedQInfo]=quantize_power_matrix_u16( ...
    powerVisible,powerWordBits,fixedPowerShift);
maximumP16=uint64(2^powerWordBits-1);
saturatedQ14=min(powerVisible,maximumP16);
saturatedNoise=min(noisePowerQ,maximumP16);

% Noise can remain in its original Q14 constant while the stored matrix is
% reconstructed by a shift. This minimizes loss and still reduces BRAM.
[p16AdaptiveUsers,p16AdaptiveLocal]=fixed_slnr_swap_select_imp( ...
    adaptiveReconstructed,K,Alpha,noisePowerQ,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits);
[p16FixedUsers,p16FixedLocal]=fixed_slnr_swap_select_imp( ...
    fixedReconstructed,K,Alpha,noisePowerQ,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits);
[p16ApproxUsers,p16ApproxLocal]=fixed_slnr_swap_select_approx( ...
    adaptiveReconstructed,K,Alpha,noisePowerQ,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits,bestTopC,bestM);

% A fully aligned 16-bit datapath also shifts the Q14 noise word. Rounding
% to at least one LSB prevents the thermal-noise term from disappearing.
adaptiveNoise16=max(uint64(1),round_shift_unsigned(noisePowerQ,adaptivePowerShift));
[p16AlignedUsers,p16AlignedLocal,~,~,p16AlignedExactStats]=fixed_slnr_swap_select_imp( ...
    adaptiveP16u64,K,Alpha,adaptiveNoise16,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits);
[p16AlignedApproxUsers,p16AlignedApproxLocal,~,~,p16AlignedApproxStats]=fixed_slnr_swap_select_approx( ...
    adaptiveP16u64,K,Alpha,adaptiveNoise16,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits,bestTopC,bestM);
[p16SatUsers,p16SatLocal]=fixed_slnr_swap_select_imp( ...
    saturatedQ14,K,Alpha,saturatedNoise,SwapPass,minRelativeBeamPower, ...
    scoreFracBits,logLutBits);

p16Names=["Full precision reference";"U16 adaptive BFP + full noise"; ...
    "U16 adaptive BFP + Top8/M3";"U16 adaptive fully aligned"; ...
    "U16 aligned + Top8/M3"; ...
    "U16 fixed shift-20 + full noise";"U16 Q14 direct saturation"];
p16Users={impUsers;p16AdaptiveUsers;p16ApproxUsers;p16AlignedUsers; ...
    p16AlignedApproxUsers;p16FixedUsers;p16SatUsers};
p16LocalCodes={impLocalCodes;p16AdaptiveLocal;p16ApproxLocal;p16AlignedLocal; ...
    p16AlignedApproxLocal;p16FixedLocal;p16SatLocal};
p16Shift=[0;adaptivePowerShift;adaptivePowerShift;adaptivePowerShift; ...
    adaptivePowerShift;fixedPowerShift;0];
p16Rate=zeros(numel(p16Names),1); p16SameUsers=false(numel(p16Names),1); p16SameCodes=false(numel(p16Names),1);
for test=1:numel(p16Names)
    globalCodes=visibleCodes(p16LocalCodes{test});
    Wtest=normalized_precoder(codebookReal,codebookImag,codeEnergy,globalCodes);
    p16Rate(test)=calculate_sum_rate(channelFloat(p16Users{test},:),Wtest,noiseW,PstreamW);
    p16SameUsers(test)=isequal(p16Users{test},impUsers);
    p16SameCodes(test)=isequal(globalCodes,impCodes);
end
p16Loss=max(0,100*(impSumRate-p16Rate)/impSumRate);
p16Nrmse=[0;adaptiveQInfo.nrmse;adaptiveQInfo.nrmse;adaptiveQInfo.nrmse; ...
    adaptiveQInfo.nrmse;fixedQInfo.nrmse; ...
    norm(double(saturatedQ14)-double(powerVisible),'fro')/norm(double(powerVisible),'fro')];
p16ZeroPercent=[0;adaptiveQInfo.zeroPercent;adaptiveQInfo.zeroPercent;adaptiveQInfo.zeroPercent; ...
    adaptiveQInfo.zeroPercent; ...
    fixedQInfo.zeroPercent;100*nnz(saturatedQ14==0)/numel(saturatedQ14)];
p16StoredBits=[guaranteedPowerBits;repmat(powerWordBits,numel(p16Names)-1,1)];
power16Table=table(p16Names,p16StoredBits,p16Shift,p16Nrmse, ...
    p16ZeroPercent,p16Rate,p16Loss,p16SameUsers,p16SameCodes, ...
    'VariableNames',{'Method','StoredBits','SharedRightShift','PowerNRMSE', ...
    'ZeroEntries_percent','SumRate_bit_s_Hz','RateLoss_percent','SameUsers','SameCodes'});
fprintf('\n=== 16-bit power-matrix experiment ===\n');
fprintf('Power maximum %u requires %d active bits; adaptive shared shift is %d.\n', ...
    powerMaximum,activePowerBits,adaptivePowerShift);
disp(power16Table);

% MATLAB timing uses identical uint64 containers, so this measures only
% algorithm/data effects. FPGA width-related Fmax/resource gains require RTL.
p16TimingRepeats=20;
fullExactWidthTimes=zeros(p16TimingRepeats,1); fullApproxWidthTimes=zeros(p16TimingRepeats,1);
p16ExactTimes=zeros(p16TimingRepeats,1); p16ApproxTimes=zeros(p16TimingRepeats,1);
for repeat=1:p16TimingRepeats
    timer=tic;
    fixed_slnr_swap_select_imp(powerVisible,K,Alpha,noisePowerQ, ...
        SwapPass,minRelativeBeamPower,scoreFracBits,logLutBits);
    fullExactWidthTimes(repeat)=toc(timer);
    timer=tic;
    fixed_slnr_swap_select_imp(adaptiveP16u64,K,Alpha,adaptiveNoise16, ...
        SwapPass,minRelativeBeamPower,scoreFracBits,logLutBits);
    p16ExactTimes(repeat)=toc(timer);
    timer=tic;
    fixed_slnr_swap_select_approx(powerVisible,K,Alpha,noisePowerQ, ...
        SwapPass,minRelativeBeamPower,scoreFracBits,logLutBits,bestTopC,bestM);
    fullApproxWidthTimes(repeat)=toc(timer);
    timer=tic;
    fixed_slnr_swap_select_approx(adaptiveP16u64,K,Alpha,adaptiveNoise16, ...
        SwapPass,minRelativeBeamPower,scoreFracBits,logLutBits,bestTopC,bestM);
    p16ApproxTimes(repeat)=toc(timer);
end
p16FullExactTime=median(fullExactWidthTimes); p16FullApproxTime=median(fullApproxWidthTimes);
p16ExactTime=median(p16ExactTimes); p16ApproxTime=median(p16ApproxTimes);
fprintf('Full-precision exact paired MATLAB time: %.6f s.\n',p16FullExactTime);
fprintf('U16 aligned exact MATLAB time: %.6f s (%.3fx vs original).\n', ...
    p16ExactTime,baseTime/p16ExactTime);
fprintf('Full-precision Top-%d/M=%d paired MATLAB time: %.6f s.\n', ...
    bestTopC,bestM,p16FullApproxTime);
fprintf('U16 aligned Top-%d/M=%d MATLAB time: %.6f s (%.3fx vs original).\n', ...
    bestTopC,bestM,p16ApproxTime,baseTime/p16ApproxTime);
fprintf('Top-%d/M=%d work: full %d visits/%d compares; U16 %d visits/%d compares.\n', ...
    bestTopC,bestM, ...
    bestApproxStats.candidatesVisited+bestApproxStats.boundCandidatesVisited, ...
    bestApproxStats.ratioComparisons, ...
    p16AlignedApproxStats.candidatesVisited+p16AlignedApproxStats.boundCandidatesVisited, ...
    p16AlignedApproxStats.ratioComparisons);
fprintf('Exact multiword fallbacks caused by near/equal products: full %d; U16 %d.\n', ...
    bestApproxStats.multiwordFallbacks,p16AlignedApproxStats.multiwordFallbacks);

%% ---------------- Low-bit gain / Stage-1 datapath sweep ----------------
% Reducing the reciprocal-norm fractional precision shortens both the
% MAC-times-gain response and the transient squarer. Every candidate is
% converted back to Q14 power, then stored as the same U16 block format.
gainFracGrid=[3,4,5,6,7,8,9,10,12,15]; numberGainTests=numel(gainFracGrid);
gainWordBits=zeros(numberGainTests,1); responseSignedBits=zeros(numberGainTests,1);
squareUnsignedBits=zeros(numberGainTests,1); gainPowerShift=zeros(numberGainTests,1);
gainRate=zeros(numberGainTests,1); gainLoss=zeros(numberGainTests,1);
gainSameUsers=false(numberGainTests,1); gainSameCodes=false(numberGainTests,1);
gainPowerNrmse=zeros(numberGainTests,1); gainSelectedUsers=cell(numberGainTests,1);
gainSelectedCodes=cell(numberGainTests,1); gainWords=cell(numberGainTests,1);
for test=1:numberGainTests
    fractionBits=gainFracGrid(test);
    [testPower,testGain,testResponseBits,testSquareBits]=power_with_gain_precision( ...
        macReal,macImag,codeEnergy,fractionBits,14);
    testVisible=testPower(:,visibleCodes);
    testActiveBits=max(1,ceil(log2(double(max(testVisible(:)))+1)));
    testShift=max(0,testActiveBits-powerWordBits);
    [testP16,testReconstructed,testQInfo]=quantize_power_matrix_u16( ...
        testVisible,powerWordBits,testShift);
    testNoise16=max(uint64(1),round_shift_unsigned(noisePowerQ,testShift));
    [testUsers,testLocalCodes]=fixed_slnr_swap_select_approx( ...
        uint64(testP16),K,Alpha,testNoise16,SwapPass,minRelativeBeamPower, ...
        scoreFracBits,logLutBits,bestTopC,bestM);
    testCodes=visibleCodes(testLocalCodes);
    testW=(double(codebookReal(:,testCodes))+1j*double(codebookImag(:,testCodes))) ...
        .* (double(testGain(testCodes))/2^fractionBits);
    testRate=calculate_sum_rate(channelFloat(testUsers,:),testW,noiseW,PstreamW);
    gainWordBits(test)=max(1,ceil(log2(double(max(testGain))+1)));
    responseSignedBits(test)=testResponseBits; squareUnsignedBits(test)=testSquareBits;
    gainPowerShift(test)=testShift; gainRate(test)=testRate;
    gainLoss(test)=max(0,100*(impSumRate-testRate)/impSumRate);
    gainSameUsers(test)=isequal(testUsers,impUsers); gainSameCodes(test)=isequal(testCodes,impCodes);
    gainPowerNrmse(test)=testQInfo.nrmse; gainSelectedUsers{test}=testUsers;
    gainSelectedCodes{test}=testCodes; gainWords{test}=testGain;
end
gainPrecisionTable=table(gainFracGrid(:),gainWordBits,responseSignedBits, ...
    squareUnsignedBits,gainPowerShift,gainPowerNrmse,gainRate,gainLoss, ...
    gainSameUsers,gainSameCodes, ...
    'VariableNames',{'GainFractionBits','GainActiveBits','ResponseSignedBits', ...
    'SquareUnsignedBits','PowerSharedShift','PowerNRMSE','SumRate_bit_s_Hz', ...
    'RateLoss_percent','SameUsers','SameCodes'});
validGain=find(gainLoss<5 & gainSameUsers & gainSameCodes);
assert(~isempty(validGain),'No low-bit gain configuration preserved scheduling below 5%% loss.');
selectedGainRow=validGain(1); selectedGainFracBits=gainFracGrid(selectedGainRow);
fprintf('\n=== Low-bit gain precision sweep ===\n'); disp(gainPrecisionTable);
fprintf('Lowest unchanged configuration: gain Q%d fractional bits, %d active gain bits, response %d bits, square %d bits.\n', ...
    selectedGainFracBits,gainWordBits(selectedGainRow),responseSignedBits(selectedGainRow), ...
    squareUnsignedBits(selectedGainRow));

%% ---------------- Low-bit score/LUT sweep and Stage-3 audit ----------------
[lowPowerQ14,lowGainQ,~,~]=power_with_gain_precision( ...
    macReal,macImag,codeEnergy,selectedGainFracBits,14);
lowVisible=lowPowerQ14(:,visibleCodes);
lowActiveBits=max(1,ceil(log2(double(max(lowVisible(:)))+1)));
lowPowerShift=max(0,lowActiveBits-powerWordBits);
[lowP16,~,~]=quantize_power_matrix_u16(lowVisible,powerWordBits,lowPowerShift);
lowNoise16=max(uint64(1),round_shift_unsigned(noisePowerQ,lowPowerShift));
scoreFracGrid=[4,6,8,10,12,16,20]; scoreLutGrid=[4,6,8,10];
numberScoreTests=numel(scoreFracGrid)*numel(scoreLutGrid);
scoreTestFrac=zeros(numberScoreTests,1); scoreTestLut=zeros(numberScoreTests,1);
scoreTotalBits=zeros(numberScoreTests,1); scoreRate=zeros(numberScoreTests,1);
scoreLoss=zeros(numberScoreTests,1); scoreSameUsers=false(numberScoreTests,1); scoreSameCodes=false(numberScoreTests,1);
row=0;
for fracIndex=1:numel(scoreFracGrid)
    for lutIndex=1:numel(scoreLutGrid)
        row=row+1; testScoreFrac=scoreFracGrid(fracIndex); testLut=scoreLutGrid(lutIndex);
        [testUsers,testLocalCodes,testScoreQ]=fixed_slnr_swap_select_approx( ...
            uint64(lowP16),K,Alpha,lowNoise16,SwapPass,minRelativeBeamPower, ...
            testScoreFrac,testLut,bestTopC,bestM);
        testCodes=visibleCodes(testLocalCodes);
        testW=(double(codebookReal(:,testCodes))+1j*double(codebookImag(:,testCodes))) ...
            .* (double(lowGainQ(testCodes))/2^selectedGainFracBits);
        testRate=calculate_sum_rate(channelFloat(testUsers,:),testW,noiseW,PstreamW);
        scoreTestFrac(row)=testScoreFrac; scoreTestLut(row)=testLut;
        scoreTotalBits(row)=max(1,ceil(log2(double(testScoreQ)+1)));
        scoreRate(row)=testRate; scoreLoss(row)=max(0,100*(impSumRate-testRate)/impSumRate);
        scoreSameUsers(row)=isequal(testUsers,impUsers); scoreSameCodes(row)=isequal(testCodes,impCodes);
    end
end
scorePrecisionTable=table(scoreTestFrac,scoreTestLut,scoreTotalBits,scoreRate,scoreLoss,scoreSameUsers,scoreSameCodes, ...
    'VariableNames',{'ScoreFractionBits','LogLutAddressBits','ScoreActiveBits', ...
    'SumRate_bit_s_Hz','RateLoss_percent','SameUsers','SameCodes'});
validScore=find(scoreLoss<5 & scoreSameUsers & scoreSameCodes);
assert(~isempty(validScore),'No low-bit score configuration preserved the scheduling result.');
[~,scoreRank]=sortrows([scoreTotalBits(validScore),scoreTestLut(validScore),scoreTestFrac(validScore)],[1 2 3]);
selectedScoreRow=validScore(scoreRank(1)); selectedScoreFracBits=scoreTestFrac(selectedScoreRow); selectedLogLutBits=scoreTestLut(selectedScoreRow);
[finalLowUsers,finalLowLocalCodes,finalLowScoreQ,finalLowFractions,finalLowStats]= ...
    fixed_slnr_swap_select_approx(uint64(lowP16),K,Alpha,lowNoise16, ...
    SwapPass,minRelativeBeamPower,selectedScoreFracBits,selectedLogLutBits,bestTopC,bestM);
finalLowCodes=visibleCodes(finalLowLocalCodes);
assert(isequal(finalLowUsers,impUsers) && isequal(finalLowCodes,impCodes), ...
    'The selected low-bit scheduler configuration changed the scheduling result.');

lowSelectedUsers=gainSelectedUsers{selectedGainRow}; lowSelectedCodes=gainSelectedCodes{selectedGainRow};
[lowPayloadReal,lowPayloadImag]=deterministic_qpsk(K,Nsym);
[lowAntennaReal,lowAntennaImag]=ternary_payload_synthesis( ...
    codebookReal(:,lowSelectedCodes),codebookImag(:,lowSelectedCodes), ...
    lowPayloadReal,lowPayloadImag,lowGainQ(lowSelectedCodes));
lowOutputActual=max(abs(double([lowAntennaReal(:);lowAntennaImag(:)])));
lowOutputActualBits=1+ceil(log2(lowOutputActual+1));
perAntennaBound=(abs(double(codebookReal(:,lowSelectedCodes)))+ ...
    abs(double(codebookImag(:,lowSelectedCodes))))*double(lowGainQ(lowSelectedCodes)).';
lowOutputBound=max(perAntennaBound); lowOutputBoundBits=1+ceil(log2(lowOutputBound+1));
lowDriveBits=1+ceil(log2(double(max(lowGainQ(lowSelectedCodes)))+1));
fprintf('\n=== Low-bit score and Stage-3 audit ===\n');
fprintf('Lowest unchanged score: %d fractional bits, %d-bit LUT address, %d active total-score bits.\n', ...
    selectedScoreFracBits,selectedLogLutBits,scoreTotalBits(selectedScoreRow));
fprintf('QPSK drive %d signed bits; Stage-3 output %d-bit bound (%d bits observed).\n', ...
    lowDriveBits,lowOutputBoundBits,lowOutputActualBits);

%% ---------------- Stage 3: normalized random 16-QAM transmission ----------------
dacRateHz=20e6; transmissionTimeS=4.5e-3;
T=round(dacRateHz*transmissionTimeS);
assert(T==90000,'20 MHz over 4.5 ms must produce 90,000 complex samples.');
qamSeed=20260916;
[qamRealQ8,qamImagQ8,qamInfo]=normalized_16qam_q8(K,T,qamSeed);

% W is the 128-by-8 selected ternary codebook. The Q7 gain mantissa is
% multiplied with each signed 8-bit data component before the ternary MAC.
stage3Timer=tic;
[txRealQ,txImagQ,txInfo]=ternary_16qam_synthesis( ...
    codebookReal(:,lowSelectedCodes),codebookImag(:,lowSelectedCodes), ...
    qamRealQ8,qamImagQ8,lowGainQ(lowSelectedCodes),selectedGainFracBits);
stage3RuntimeS=toc(stage3Timer);

% Exact audit on a small block: doubles are exact for these small integers.
auditColumns=1:min(512,T);
integerW=(double(codebookReal(:,lowSelectedCodes))+1j*double(codebookImag(:,lowSelectedCodes))) ...
    .* double(lowGainQ(lowSelectedCodes));
integerS=double(qamRealQ8(:,auditColumns))+1j*double(qamImagQ8(:,auditColumns));
integerReference=integerW*integerS;
integerOutput=double(txRealQ(:,auditColumns))+1j*double(txImagQ(:,auditColumns));
integerError=max(abs(integerReference(:)-integerOutput(:)));
assert(integerError==0,'The Stage-3 fixed-point complex MAC failed its exact audit.');

payloadBits=K*T*4;
payloadRateBps=payloadBits/transmissionTimeS;
fprintf('\n=== Stage-3 normalized 16-QAM transmission ===\n');
fprintf('T=%d at %.1f MHz over %.1f ms; payload %.3f Mbit (%.1f Mbit/s).\n', ...
    T,dacRateHz/1e6,transmissionTimeS*1e3,payloadBits/1e6,payloadRateBps/1e6);
fprintf('Q8 levels I/Q: %s; ideal/quantized average symbol power %.6f / %.6f.\n', ...
    mat2str(qamInfo.integerLevels),qamInfo.idealAveragePower,qamInfo.quantizedAveragePower);
fprintf('16-QAM input EVM %.4f%%; Stage-3 output bound %d signed bits, observed %d bits.\n', ...
    100*qamInfo.inputEvm,txInfo.requiredSignedBits,txInfo.observedSignedBits);
fprintf('Generated %dx%d complex antenna samples in %.3f s; saturation count %d.\n', ...
    Nt,T,stage3RuntimeS,txInfo.saturationCount);
power16TimingTable=table( ...
    ["Original divider";"Full precision exact IMP";"Full precision Top8/M3"; ...
     "U16 aligned exact IMP";"U16 aligned Top8/M3"], ...
    [baseTime;p16FullExactTime;p16FullApproxTime;p16ExactTime;p16ApproxTime], ...
    baseTime./[baseTime;p16FullExactTime;p16FullApproxTime;p16ExactTime;p16ApproxTime], ...
    'VariableNames',{'Scheduler','MedianRuntime_s','SpeedupVsOriginal'});

results=struct();
results.configuration=struct('horizontal',Nh,'vertical',Nv,'antennas',Nt, ...
    'candidateUsers',B,'selectedStreams',K,'visibleCodewords',numel(visibleCodes), ...
    'channelBits',channelBits,'scoreFracBits',scoreFracBits,'logLutBits',logLutBits);
results.baseline=struct('selectedUsers',baseUsers,'selectedCodes',baseCodes, ...
    'score',baseScore,'metricQ20_12',baseMetricQ,'sumRateBpsHz',baseSumRate, ...
    'runtimeSamplesS',baseTimes,'medianRuntimeS',baseTime);
results.improved=struct('selectedUsers',impUsers,'selectedCodes',impCodes, ...
    'scoreQ',impScoreQ,'fractionNumerator',impFractions.numerator, ...
    'fractionDenominator',impFractions.denominator,'sumRateBpsHz',impSumRate, ...
    'runtimeSamplesS',impTimes,'medianRuntimeS',impTime,'stats',impStats);
results.comparison=struct('sameUsers',sameUsers,'sameCodes',sameCodes, ...
    'rateDifferenceBpsHz',impSumRate-baseSumRate,'runtimeSpeedup',speedup);
results.approximate=struct('sweep',approxSweep,'selectedRow',bestApproxRow, ...
    'topC',bestTopC,'swapCandidatesM',bestM,'selectedUsers',bestApproxUsers, ...
    'selectedCodes',bestApproxCodes,'sumRateBpsHz',bestApproxRate, ...
    'rateLossPercent',bestApproxLoss,'medianRuntimeS',bestApproxTime, ...
    'speedupVsOriginal',baseTime/bestApproxTime);
results.power16=struct('table',power16Table,'wordBits',powerWordBits, ...
    'adaptiveShift',adaptivePowerShift,'fixedGuaranteedShift',fixedPowerShift, ...
    'adaptiveMantissa',adaptiveP16,'fixedMantissa',fixedP16, ...
    'adaptiveNoiseAligned',adaptiveNoise16,'exactStats',p16AlignedExactStats, ...
    'approxStats',p16AlignedApproxStats,'fullPrecisionApproxStats',bestApproxStats, ...
    'fullExactRuntimeSamplesS',fullExactWidthTimes, ...
    'fullApproxRuntimeSamplesS',fullApproxWidthTimes, ...
    'fullExactMedianRuntimeS',p16FullExactTime, ...
    'fullApproxMedianRuntimeS',p16FullApproxTime,'exactRuntimeSamplesS',p16ExactTimes, ...
    'exactMedianRuntimeS',p16ExactTime,'approxRuntimeSamplesS',p16ApproxTimes, ...
    'approxMedianRuntimeS',p16ApproxTime,'exactSpeedupVsOriginal',baseTime/p16ExactTime, ...
    'approxSpeedupVsOriginal',baseTime/p16ApproxTime,'timingTable',power16TimingTable);
results.lowBitGain=struct('table',gainPrecisionTable,'selectedRow',selectedGainRow, ...
    'selectedFractionBits',selectedGainFracBits,'selectedGainWords',gainWords{selectedGainRow}, ...
    'selectedUsers',gainSelectedUsers{selectedGainRow}, ...
    'selectedCodes',gainSelectedCodes{selectedGainRow});
results.lowBitScore=struct('table',scorePrecisionTable,'selectedRow',selectedScoreRow, ...
    'fractionBits',selectedScoreFracBits,'logLutAddressBits',selectedLogLutBits, ...
    'scoreActiveBits',scoreTotalBits(selectedScoreRow),'scoreQ',finalLowScoreQ, ...
    'fractions',finalLowFractions,'stats',finalLowStats, ...
    'selectedUsers',finalLowUsers,'selectedCodes',finalLowCodes);
results.lowBitSynthesis=struct('driveSignedBits',lowDriveBits, ...
    'outputBound',lowOutputBound,'outputBoundSignedBits',lowOutputBoundBits, ...
    'outputObservedSignedBits',lowOutputActualBits,'antennaReal',lowAntennaReal, ...
    'antennaImag',lowAntennaImag);
results.dataTransmission=struct('modulation','normalized 16-QAM','dacRateHz',dacRateHz, ...
    'durationS',transmissionTimeS,'samples',T,'streams',K,'payloadBits',payloadBits, ...
    'payloadRateBps',payloadRateBps,'qam',qamInfo,'fixedMac',txInfo, ...
    'runtimeS',stage3RuntimeS,'selectedUsers',lowSelectedUsers, ...
    'selectedCodes',lowSelectedCodes);
results.channel=struct('realQ8',channelQ8Real,'imagQ8',channelQ8Imag, ...
    'scale',channelScale,'info',channelInfo);
results.query=struct('powerQ14',beamPowerQ,'noisePowerQ14',noisePowerQ, ...
    'responseRealQ15',normalizedResponseRealQ15, ...
    'responseImagQ15',normalizedResponseImagQ15);
results.synthesis=struct('payloadReal',payloadReal,'payloadImag',payloadImag, ...
    'antennaRealQ15',antennaRealQ15,'antennaImagQ15',antennaImagQ15);
save(fullfile(workDir,'UPA128_IMP_results.mat'),'results','-v7.3');
stage3Results=results.dataTransmission;
save(fullfile(workDir,'UPA128_IMP_16QAM_results.mat'), ...
    'stage3Results','qamRealQ8','qamImagQ8','txRealQ','txImagQ','-v7.3');
writetable(comparisonTable,fullfile(workDir,'UPA128_IMP_comparison.csv'));
writetable(approxSweep,fullfile(workDir,'UPA128_IMP_approx_sweep.csv'));
writetable(power16Table,fullfile(workDir,'UPA128_IMP_power16.csv'));
writetable(power16TimingTable,fullfile(workDir,'UPA128_IMP_power16_timing.csv'));
writetable(gainPrecisionTable,fullfile(workDir,'UPA128_IMP_lowbit_gain.csv'));
writetable(scorePrecisionTable,fullfile(workDir,'UPA128_IMP_lowbit_score.csv'));

%% ======================== Local functions ===============================
function [Z,info] = fit_proposed_1bit_codebook(A,D,cfg)
    Nt=size(D,1); Nc=size(D,2); G=A*A'; lipschitz=2*norm(G,2)+cfg.gamma;
    mu=cfg.mu0; Z=project_sparse_alphabet(D,[-1,0,1],cfg.lambda,cfg.rho);
    targetGram=D'*D; objective=zeros(cfg.maxIter,1); previous=inf;
    for iteration=1:cfg.maxIter
        responseError=A'*(A*Z-D);
        gradient=2*A*responseError+cfg.gamma*Z*(Z'*Z-targetGram);
        current=gram_loss(A*Z-D,Z'*Z-targetGram,cfg.gamma);
        accepted=false; localMu=mu;
        while ~accepted
            trial=project_sparse_alphabet(Z-gradient/(lipschitz+localMu), ...
                [-1,0,1],cfg.lambda,cfg.rho);
            trialObjective=gram_loss(A*trial-D,trial'*trial-targetGram,cfg.gamma);
            accepted=trialObjective<=current || localMu>=1e8;
            if ~accepted, localMu=localMu*cfg.backtrack; end
        end
        Z=trial; objective(iteration)=trialObjective; mu=max(cfg.mu0,localMu/cfg.backtrack);
        if abs(previous-trialObjective)<=cfg.tol*max(1,previous), break; end
        previous=trialObjective;
    end
    objective=objective(1:iteration);
    info=struct('iterations',iteration,'objective',objective, ...
        'finalObjective',objective(end),'matrixSize',[Nt,Nc]);
end

function Z = project_sparse_alphabet(W,alphabet,lambda,rho)
    candidates=alphabet(:).'; Zr=zeros(size(W)); Zi=zeros(size(W));
    for part=1:2
        if part==1, V=real(W); else, V=imag(W); end
        cost=zeros([size(V),numel(candidates)]);
        for q=1:numel(candidates)
            cost(:,:,q)=(V-candidates(q)).^2+lambda*(candidates(q)~=0)/rho;
        end
        [~,idx]=min(cost,[],3); Q=reshape(candidates(idx),size(V));
        if part==1, Zr=Q; else, Zi=Q; end
    end
    Z=Zr+1j*Zi;
end

function value = gram_loss(responseError,gramError,gamma)
    value=norm(responseError,'fro')^2+0.5*gamma*norm(gramError,'fro')^2;
end

function [H,info] = deterministic_special_upa_channel(pos,bs,arrayPos,fc,cfg)
    c0=3e8; B=size(pos,1); Nt=size(arrayPos,1);
    relative=pos-bs;
    distance2D=hypot(relative(:,1),relative(:,2));
    distance3D=sqrt(sum(relative.^2,2));
    azimuth=atan2d(relative(:,2),relative(:,1));
    elevation=atan2d(relative(:,3),distance2D);
    isLOS=cfg.losMask(:);
    assert(numel(isLOS)==B && all(pos(:,3)<bs(3)));
    pathLossDb=zeros(B,1); H=zeros(B,Nt);
    pathAzEl=cell(B,1); pathPower=cell(B,1); pathDelay=cell(B,1);
    baseAzOffset=[0,6,-11,17]; baseElOffset=[0,2.5,-3.5,5.0];
    for user=1:B
        pathLossDb(user)=umi_pathloss_deterministic(distance2D(user), ...
            distance3D(user),fc,bs(3),max(pos(user,3),1.5),isLOS(user));
        beta=10^(-pathLossDb(user)/10);
        if isLOS(user), powers=[0.74,0.14,0.08,0.04]; angularScale=0.72;
        else, powers=[0.48,0.27,0.16,0.09]; angularScale=1.15; end
        directionSign=1-2*mod(user,2);
        azPath=azimuth(user)+directionSign*angularScale*baseAzOffset;
        elPath=elevation(user)+angularScale*baseElOffset.*[1,directionSign,1,directionSign];
        delays=[0,45+0.7*user,125+1.1*user,260+1.7*user]*1e-9;
        row=zeros(1,Nt);
        for path=1:4
            steering=upa_channel_row(arrayPos,azPath(path),elPath(path),cfg.elementExponent);
            deterministicPhase=2*pi*mod(0.173*user+0.271*path+0.037*user*path,1);
            propagationPhase=-2*pi*fc*(distance3D(user)/c0+delays(path));
            coefficient=sqrt(beta*Nt*powers(path))*exp(1j*(propagationPhase+deterministicPhase));
            row=row+coefficient*steering;
        end
        H(user,:)=row; pathAzEl{user}=[azPath(:),elPath(:)]; pathPower{user}=powers; pathDelay{user}=delays;
    end
    info=struct('pos',pos,'baseStation',bs,'distance2D',distance2D, ...
        'distance3D',distance3D,'azimuthDeg',azimuth,'elevationDeg',elevation, ...
        'height',pos(:,3),'isLOS',isLOS,'pathLossDb',pathLossDb, ...
        'pathAzEl',{pathAzEl},'pathPower',{pathPower},'pathDelaySec',{pathDelay},'deterministic',true);
end

function row = upa_channel_row(arrayPos,azimuth,elevation,elementExponent)
    u=[cosd(elevation)*cosd(azimuth);cosd(elevation)*sind(azimuth);sind(elevation)];
    row=exp(1j*2*pi*(arrayPos*u)).'/sqrt(size(arrayPos,1));
    if elementExponent>0, row=row*max(u(1),0)^elementExponent; end
end

function loss = umi_pathloss_deterministic(d2D,d3D,fc,hBS,hUT,isLOS)
    c0=3e8; fcGHz=fc/1e9; d2D=max(d2D,10); d3D=max(d3D,10);
    breakPoint=4*max(hBS-1,0.1)*max(hUT-1,0.1)*fc/c0;
    los1=32.4+21*log10(d3D)+20*log10(fcGHz);
    los2=32.4+40*log10(d3D)+20*log10(fcGHz)-9.5*log10(breakPoint^2+(hBS-hUT)^2);
    losLoss=los1*(d2D<=breakPoint)+los2*(d2D>breakPoint);
    if isLOS, loss=losLoss;
    else, nlos=35.3*log10(d3D)+22.4+21.3*log10(fcGHz)-0.3*(hUT-1.5); loss=max(losLoss,nlos); end
end

function [realQ,imagQ,scale] = quantize_channel_q8(H)
    peak=max([abs(real(H(:)));abs(imag(H(:)))]); scale=max(peak/127,realmin);
    realQ=int8(max(-127,min(127,round(real(H)/scale))));
    imagQ=int8(max(-127,min(127,round(imag(H)/scale))));
end

function [outReal,outImag] = ternary_complex_mac(Hr,Hi,Wr,Wi)
    [B,Nt]=size(Hr); Nc=size(Wr,2); outReal=zeros(B,Nc,'int32'); outImag=zeros(B,Nc,'int32');
    for u=1:B
        for c=1:Nc
            ar=int32(0); ai=int32(0);
            for n=1:Nt
                hr=int32(Hr(u,n)); hi=int32(Hi(u,n)); wr=int32(Wr(n,c)); wi=int32(Wi(n,c));
                ar=ar+hr*wr-hi*wi; ai=ai+hr*wi+hi*wr;
            end
            outReal(u,c)=ar; outImag(u,c)=ai;
        end
    end
end

function [powerQ,responseRealQ15,responseImagQ15] = normalized_power_fixed(macReal,macImag,gainQ15,dropBits)
    [B,Nc]=size(macReal); responseRealQ15=zeros(B,Nc,'int64'); responseImagQ15=zeros(B,Nc,'int64'); powerQ=zeros(B,Nc,'uint64');
    rounding=uint64(2^(dropBits-1));
    for user=1:B
        for code=1:Nc
            gain=int64(gainQ15(code)); rr=int64(macReal(user,code))*gain; ii=int64(macImag(user,code))*gain;
            responseRealQ15(user,code)=rr; responseImagQ15(user,code)=ii;
            fullPower=uint64(abs(rr))*uint64(abs(rr))+uint64(abs(ii))*uint64(abs(ii));
            powerQ(user,code)=bitshift(fullPower+rounding,-dropBits);
        end
    end
end

function [users,codes,totalScore,chosenMetricQ] = fixed_slnr_swap_select_ref(powerQ,K,Alpha,noiseQ,maxPass,metricBits,metricFracBits,minRelativePower)
    [B,Nc]=size(powerQ); strongest=max(powerQ,[],2);
    order=stable_descending_order(strongest); users=order(1:K).';
    [codes,totalScore,chosenMetricQ]=assign_fixed_codes_ref(powerQ,users,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower);
    for pass=1:max(0,round(maxPass))
        improved=false;
        for position=1:K
            alternatives=setdiff(1:B,users,'stable'); bestUsers=users; bestCodes=codes; bestScore=totalScore; bestMetric=chosenMetricQ;
            for candidate=alternatives
                trial=users; trial(position)=candidate;
                [trialCodes,trialScore,trialMetric]=assign_fixed_codes_ref(powerQ,trial,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower);
                if trialScore>bestScore+1e-12
                    bestUsers=trial; bestCodes=trialCodes; bestScore=trialScore; bestMetric=trialMetric;
                end
            end
            if bestScore>totalScore+1e-12
                users=bestUsers; codes=bestCodes; totalScore=bestScore; chosenMetricQ=bestMetric; improved=true;
            end
        end
        if ~improved, break; end
    end
end

function [codes,totalScore,selectedMetric] = assign_fixed_codes_ref(powerQ,users,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower)
    selectedPower=powerQ(users,:); [K,Nc]=size(selectedPower);
    metric=fixed_slnr_metric_ref(selectedPower,noiseQ,metricBits,metricFracBits);
    relativeScale=uint64(2^16); relativeThresholdQ=uint64(round(minRelativePower*double(relativeScale)));
    eligible=false(K,Nc);
    for row=1:K
        rowPeak=max(selectedPower(row,:)); eligible(row,:)=selectedPower(row,:)*relativeScale>=rowPeak*relativeThresholdQ;
    end
    codes=ones(1,K); selectedMetric=zeros(1,K,'uint32'); openUser=true(1,K); usedCode=false(1,Nc); available=true(1,Nc);
    alphaScale=uint64(2^15); alphaSquaredQ=uint64(round(Alpha^2*double(alphaScale)));
    for assignment=1:K
        masked=double(metric); masked(~openUser,:)=-inf; masked(:,~available)=-inf; masked(~eligible)=-inf;
        [bestValue,index]=max(masked(:));
        if ~isfinite(bestValue)
            available=~usedCode; if ~any(available), available(:)=true; end
            masked=double(metric); masked(~openUser,:)=-inf; masked(:,~available)=-inf; masked(~eligible)=-inf;
            [bestValue,index]=max(masked(:));
            if ~isfinite(bestValue)
                masked=double(metric); masked(~openUser,:)=-inf; masked(:,~available)=-inf; [~,index]=max(masked(:));
            end
        end
        [row,column]=ind2sub([K,Nc],index); codes(row)=column; selectedMetric(row)=metric(row,column);
        openUser(row)=false; usedCode(column)=true;
        if selectedPower(row,column)>0
            available(selectedPower(row,:)*alphaScale>=selectedPower(row,column)*alphaSquaredQ)=false;
        end
        available(usedCode)=false;
        if ~any(available) && any(openUser), available=~usedCode; if ~any(available), available(:)=true; end, end
    end
    totalScore=sum(log2(1+double(selectedMetric)/2^metricFracBits));
end

function metricQ = fixed_slnr_metric_ref(powerQ,noiseQ,metricBits,metricFracBits)
    [K,Nc]=size(powerQ); metricQ=zeros(K,Nc,'uint32'); fractionScale=uint64(2^metricFracBits); maximum=uint64(2^metricBits-1); columnTotal=sum(powerQ,1);
    for row=1:K
        for column=1:Nc
            signal=powerQ(row,column); denominator=max(columnTotal(column)-signal+noiseQ,uint64(1));
            quotient=idivide(signal*fractionScale,denominator,'floor'); metricQ(row,column)=uint32(min(quotient,maximum));
        end
    end
end

function [users,codes,totalScoreQ,fractions,stats] = fixed_slnr_swap_select_imp(powerQ,K,Alpha,noiseQ,maxPass,minRelativePower,scoreFracBits,logLutBits)
    [B,Nc]=size(powerQ); assert(K<=B && K<=Nc); assert(max(powerQ(:))<2^52 && noiseQ<2^52);
    stats=zero_scheduler_stats();
    strongest=max(powerQ,[],2); userOrder=stable_descending_order(strongest); users=userOrder(1:K).';
    sortedColumns=zeros(B,Nc,'uint16'); eligible=false(B,Nc);
    relativeScale=uint64(2^16); relativeThresholdQ=uint64(round(minRelativePower*double(relativeScale)));
    for user=1:B
        sortedColumns(user,:)=uint16(stable_descending_order(powerQ(user,:)));
        eligible(user,:)=powerQ(user,:)*relativeScale>=strongest(user)*relativeThresholdQ;
    end
    % MATLAB returns double for sum(uint64). Cast back explicitly so the
    % vector add/subtract below models an unsigned FPGA accumulator.
    columnTotal=uint64(sum(double(powerQ(users,:)),1));
    [codes,totalScoreQ,fractions,local]=assign_codes_streaming(powerQ,users,columnTotal,sortedColumns,eligible,Alpha,noiseQ,scoreFracBits,logLutBits,Nc);
    stats=add_stats(stats,local); stats.assignmentsEvaluated=stats.assignmentsEvaluated+1;
    for pass=1:max(0,round(maxPass))
        improved=false;
        for position=1:K
            alternatives=setdiff(1:B,users,'stable'); bestUsers=users; bestCodes=codes; bestScoreQ=totalScoreQ; bestFractions=fractions; bestColumnTotal=columnTotal;
            oldUser=users(position);
            for candidate=alternatives
                trial=users; trial(position)=candidate;
                trialTotal=columnTotal-powerQ(oldUser,:)+powerQ(candidate,:); % incremental column sum
                [upperQ,boundStats]=strict_assignment_upper_bound(powerQ,trial,trialTotal,sortedColumns,noiseQ,scoreFracBits,logLutBits,Nc);
                stats=add_stats(stats,boundStats);
                if upperQ<=bestScoreQ
                    stats.assignmentBoundPrunes=stats.assignmentBoundPrunes+1;
                    continue
                end
                [trialCodes,trialScoreQ,trialFractions,local]=assign_codes_streaming(powerQ,trial,trialTotal,sortedColumns,eligible,Alpha,noiseQ,scoreFracBits,logLutBits,Nc);
                stats=add_stats(stats,local); stats.assignmentsEvaluated=stats.assignmentsEvaluated+1;
                if trialScoreQ>bestScoreQ
                    bestUsers=trial; bestCodes=trialCodes; bestScoreQ=trialScoreQ; bestFractions=trialFractions; bestColumnTotal=trialTotal;
                end
            end
            if bestScoreQ>totalScoreQ
                users=bestUsers; codes=bestCodes; totalScoreQ=bestScoreQ; fractions=bestFractions; columnTotal=bestColumnTotal; improved=true;
            end
        end
        if ~improved, break; end
    end
    stats.divisions=0;
    stats.referenceAssignments=1+max(0,round(maxPass))*K*(B-K);
    stats.referenceDivisions=stats.referenceAssignments*K*Nc;
end

function [users,codes,totalScoreQ,fractions,stats] = fixed_slnr_swap_select_approx(powerQ,K,Alpha,noiseQ,maxPass,minRelativePower,scoreFracBits,logLutBits,topC,maxSwapCandidates)
    [B,Nc]=size(powerQ); topC=min(max(K,round(topC)),Nc); maxSwapCandidates=max(0,round(maxSwapCandidates));
    stats=zero_scheduler_stats(); strongest=max(powerQ,[],2); userOrder=stable_descending_order(strongest); users=userOrder(1:K).';
    sortedColumns=zeros(B,Nc,'uint16'); eligible=false(B,Nc);
    relativeScale=uint64(2^16); relativeThresholdQ=uint64(round(minRelativePower*double(relativeScale)));
    for user=1:B
        sortedColumns(user,:)=uint16(stable_descending_order(powerQ(user,:)));
        eligible(user,:)=powerQ(user,:)*relativeScale>=strongest(user)*relativeThresholdQ;
    end
    columnTotal=uint64(sum(double(powerQ(users,:)),1));
    [codes,totalScoreQ,fractions,local]=assign_codes_streaming(powerQ,users,columnTotal,sortedColumns,eligible,Alpha,noiseQ,scoreFracBits,logLutBits,topC);
    stats=add_stats(stats,local); stats.assignmentsEvaluated=1;
    for pass=1:max(0,round(maxPass))
        improved=false;
        for position=1:K
            alternatives=setdiff(1:B,users,'stable');
            alternativeOrder=stable_descending_order(strongest(alternatives));
            alternatives=alternatives(alternativeOrder(1:min(maxSwapCandidates,numel(alternatives))));
            bestUsers=users; bestCodes=codes; bestScoreQ=totalScoreQ; bestFractions=fractions; bestColumnTotal=columnTotal;
            oldUser=users(position);
            for candidate=alternatives
                trial=users; trial(position)=candidate;
                trialTotal=columnTotal-powerQ(oldUser,:)+powerQ(candidate,:);
                [upperQ,boundStats]=strict_assignment_upper_bound(powerQ,trial,trialTotal,sortedColumns,noiseQ,scoreFracBits,logLutBits,topC);
                stats=add_stats(stats,boundStats);
                if upperQ<=bestScoreQ, stats.assignmentBoundPrunes=stats.assignmentBoundPrunes+1; continue; end
                [trialCodes,trialScoreQ,trialFractions,local]=assign_codes_streaming(powerQ,trial,trialTotal,sortedColumns,eligible,Alpha,noiseQ,scoreFracBits,logLutBits,topC);
                stats=add_stats(stats,local); stats.assignmentsEvaluated=stats.assignmentsEvaluated+1;
                if trialScoreQ>bestScoreQ
                    bestUsers=trial; bestCodes=trialCodes; bestScoreQ=trialScoreQ; bestFractions=trialFractions; bestColumnTotal=trialTotal;
                end
            end
            if bestScoreQ>totalScoreQ
                users=bestUsers; codes=bestCodes; totalScoreQ=bestScoreQ; fractions=bestFractions; columnTotal=bestColumnTotal; improved=true;
            end
        end
        if ~improved, break; end
    end
    stats.divisions=0;
end

function [codes,totalScoreQ,fractions,stats] = assign_codes_streaming(powerQ,users,columnTotal,sortedColumns,eligible,Alpha,noiseQ,scoreFracBits,logLutBits,candidateDepth)
    K=numel(users); Nc=size(powerQ,2); codes=ones(1,K); numerators=zeros(1,K,'uint64'); denominators=ones(1,K,'uint64');
    openUser=true(1,K); usedCode=false(1,Nc); available=true(1,Nc); stats=zero_scheduler_stats();
    alphaScale=uint64(2^15); alphaSquaredQ=uint64(round(Alpha^2*double(alphaScale)));
    for assignment=1:K
        [found,row,column,numerator,denominator,local]=stream_best_fraction(powerQ,users,columnTotal,sortedColumns,openUser,available,eligible(users,:),noiseQ,true,candidateDepth);
        stats=add_stats(stats,local);
        if ~found
            available=~usedCode; if ~any(available), available(:)=true; end
            [found,row,column,numerator,denominator,local]=stream_best_fraction(powerQ,users,columnTotal,sortedColumns,openUser,available,eligible(users,:),noiseQ,true,candidateDepth);
            stats=add_stats(stats,local);
            if ~found
                [found,row,column,numerator,denominator,local]=stream_best_fraction(powerQ,users,columnTotal,sortedColumns,openUser,available,true(K,Nc),noiseQ,false,candidateDepth);
                stats=add_stats(stats,local);
            end
        end
        assert(found,'No feasible user/codeword pair remained.');
        codes(row)=column; numerators(row)=numerator; denominators(row)=denominator;
        openUser(row)=false; usedCode(column)=true;
        selectedPower=powerQ(users(row),:);
        if numerator>0
            available(selectedPower*alphaScale>=numerator*alphaSquaredQ)=false;
        end
        available(usedCode)=false;
        if ~any(available) && any(openUser), available=~usedCode; if ~any(available), available(:)=true; end, end
    end
    totalScoreQ=int64(0);
    for row=1:K
        totalScoreQ=totalScoreQ+int64(log2_one_plus_fraction_q(numerators(row),denominators(row),scoreFracBits,logLutBits));
        stats.logLutReads=stats.logLutReads+2;
    end
    fractions=struct('numerator',numerators,'denominator',denominators);
end

function [found,bestRow,bestColumn,bestN,bestD,stats] = stream_best_fraction(powerQ,users,columnTotal,sortedColumns,openUser,available,eligible,noiseQ,useBound,candidateDepth)
    K=numel(users); Nc=size(powerQ,2); found=false; bestRow=0; bestColumn=0; bestN=uint64(0); bestD=uint64(1); bestLinear=inf; stats=zero_scheduler_stats();
    openRows=find(openUser);
    rowPeaks=max(powerQ(users(openRows),:),[],2); rowOrder=stable_descending_order(rowPeaks);
    openRows=openRows(rowOrder);
    for rr=1:numel(openRows)
        row=openRows(rr); user=users(row); order=double(sortedColumns(user,:));
        for cursor=1:min(candidateDepth,Nc)
            column=order(cursor); numerator=powerQ(user,column); stats.candidatesVisited=stats.candidatesVisited+1;
            if useBound && found
                [cmp,fallback]=compare_unsigned_fractions(numerator,noiseQ,bestN,bestD); stats.ratioComparisons=stats.ratioComparisons+1; stats.multiwordFallbacks=stats.multiwordFallbacks+fallback;
                if cmp<0, stats.ratioBoundStops=stats.ratioBoundStops+1; break; end
            end
            if ~available(column) || ~eligible(row,column), continue; end
            denominator=max(columnTotal(column)-numerator+noiseQ,uint64(1)); linearIndex=row+(column-1)*K;
            if ~found
                choose=true;
            else
                [cmp,fallback]=compare_unsigned_fractions(numerator,denominator,bestN,bestD); stats.ratioComparisons=stats.ratioComparisons+1; stats.multiwordFallbacks=stats.multiwordFallbacks+fallback;
                choose=cmp>0 || (cmp==0 && linearIndex<bestLinear);
            end
            if choose
                found=true; bestRow=row; bestColumn=column; bestN=numerator; bestD=denominator; bestLinear=linearIndex;
            end
        end
    end
end

function [upperQ,stats] = strict_assignment_upper_bound(powerQ,users,columnTotal,sortedColumns,noiseQ,scoreFracBits,logLutBits,candidateDepth)
    K=numel(users); Nc=size(powerQ,2); upperQ=int64(0); stats=zero_scheduler_stats();
    for row=1:K
        user=users(row); order=double(sortedColumns(user,:)); bestN=uint64(0); bestD=uint64(1); found=false;
        for cursor=1:min(candidateDepth,Nc)
            column=order(cursor); numerator=powerQ(user,column); stats.boundCandidatesVisited=stats.boundCandidatesVisited+1;
            if found
                [cmp,fallback]=compare_unsigned_fractions(numerator,noiseQ,bestN,bestD); stats.ratioComparisons=stats.ratioComparisons+1; stats.multiwordFallbacks=stats.multiwordFallbacks+fallback;
                if cmp<0, stats.ratioBoundStops=stats.ratioBoundStops+1; break; end
            end
            denominator=max(columnTotal(column)-numerator+noiseQ,uint64(1));
            if ~found
                choose=true;
            else
                [cmp,fallback]=compare_unsigned_fractions(numerator,denominator,bestN,bestD); stats.ratioComparisons=stats.ratioComparisons+1; stats.multiwordFallbacks=stats.multiwordFallbacks+fallback; choose=cmp>0;
            end
            if choose, found=true; bestN=numerator; bestD=denominator; end
        end
        upperQ=upperQ+int64(log2_one_plus_fraction_q(bestN,bestD,scoreFracBits,logLutBits)); stats.logLutReads=stats.logLutReads+2;
    end
end

function order = stable_descending_order(values)
    values=values(:); index=(1:numel(values)).';
    [~,order]=sortrows([-double(values),double(index)],[1 2]);
end

function [cmp,usedFallback] = compare_unsigned_fractions(a,b,c,d)
% Exact a/b versus c/d. Base-2^26 limbs keep every intermediate integer
% bounded. The first branch accelerates the MATLAB reference model: it is
% accepted only when the rounded products are separated by more than their
% combined floating-point error. Near ties fall back to the exact integer
% multiword comparator. RTL implements the same cross-products with DSPs.
    usedFallback=false; leftApprox=double(a)*double(d); rightApprox=double(c)*double(b);
    errorBound=eps(leftApprox)+eps(rightApprox);
    if abs(leftApprox-rightApprox)>errorBound
        if leftApprox>rightApprox, cmp=1; else, cmp=-1; end
        return
    end
    usedFallback=true; left=mul_u52_limbs(a,d); right=mul_u52_limbs(c,b); cmp=0;
    for limb=3:-1:1
        if left(limb)>right(limb), cmp=1; return; end
        if left(limb)<right(limb), cmp=-1; return; end
    end
end

function limbs = mul_u52_limbs(a,b)
    assert(a<2^52 && b<2^52,'Cross-product operand exceeds the proven 52-bit container.');
    % Two 26-bit limbs map directly to masks and wires in RTL. Every limb
    % product and carry remains inside uint64; no divider is inferred.
    mask=uint64(2^26-1);
    a0=bitand(a,mask); a1=bitshift(a,-26);
    b0=bitand(b,mask); b1=bitshift(b,-26);
    p0=a0*b0; l0=bitand(p0,mask); carry=bitshift(p0,-26);
    p1=a0*b1+a1*b0+carry; l1=bitand(p1,mask); carry=bitshift(p1,-26);
    l2=a1*b1+carry; limbs=[l0,l1,l2];
end

function valueQ = log2_one_plus_fraction_q(numerator,denominator,fracBits,lutBits)
    valueQ=fixed_log2_q(numerator+denominator,fracBits,lutBits)-fixed_log2_q(denominator,fracBits,lutBits);
end

function valueQ = fixed_log2_q(x,fracBits,lutBits)
% Leading-one detector plus a ROM addressed by the next lutBits bits.
    persistent lut cachedFrac cachedBits
    if isempty(lut) || cachedFrac~=fracBits || cachedBits~=lutBits
        count=2^lutBits; lut=int64(round(log2(1+(0:count-1)/count)*2^fracBits)); cachedFrac=fracBits; cachedBits=lutBits;
    end
    assert(x>0 && x<2^52);
    % MATLAB uses log2 only to emulate the FPGA leading-one priority encoder;
    % its result is an integer address and never enters a ratio calculation.
    exponent=floor(log2(double(x)));
    if exponent>=lutBits, top=bitshift(x,-(exponent-lutBits));
    else, top=bitshift(x,lutBits-exponent); end
    index=double(bitand(top,uint64(2^lutBits-1)));
    valueQ=int64(exponent)*int64(2^fracBits)+lut(index+1);
end

function stats = zero_scheduler_stats()
    stats=struct('divisions',0,'referenceDivisions',0,'referenceAssignments',0, ...
        'assignmentsEvaluated',0,'assignmentBoundPrunes',0,'candidatesVisited',0, ...
        'boundCandidatesVisited',0,'ratioComparisons',0,'multiwordFallbacks',0, ...
        'ratioBoundStops',0,'logLutReads',0);
end

function out = add_stats(a,b)
    out=a; names=fieldnames(out);
    for k=1:numel(names), out.(names{k})=out.(names{k})+b.(names{k}); end
end

function [mantissa,reconstructed,info] = quantize_power_matrix_u16(powerQ,wordBits,rightShift)
    assert(wordBits==16 && rightShift>=0 && rightShift==round(rightShift));
    maximum=uint64(2^wordBits-1);
    quantized=min(round_shift_unsigned(powerQ,rightShift),maximum);
    mantissa=uint16(quantized);
    reconstructed=bitshift(uint64(mantissa),rightShift);
    reference=double(powerQ); error=double(reconstructed)-reference;
    info=struct('wordBits',wordBits,'rightShift',rightShift, ...
        'nrmse',norm(error,'fro')/max(norm(reference,'fro'),eps), ...
        'zeroPercent',100*nnz(mantissa==0)/numel(mantissa), ...
        'saturationCount',nnz(quantized==maximum));
end

function [powerQ,gainQ,responseBits,squareBits] = power_with_gain_precision(macReal,macImag,codeEnergy,gainFractionBits,powerFractionBits)
    gainQ=uint16(round((1./sqrt(double(codeEnergy)))*2^gainFractionBits));
    [B,Nc]=size(macReal); powerQ=zeros(B,Nc,'uint64'); maximumResponse=uint64(0); maximumSquare=uint64(0);
    dropBits=2*gainFractionBits-powerFractionBits;
    for user=1:B
        for code=1:Nc
            rr=int64(macReal(user,code))*int64(gainQ(code));
            ii=int64(macImag(user,code))*int64(gainQ(code));
            maximumResponse=max(maximumResponse,max(uint64(abs(rr)),uint64(abs(ii))));
            fullPower=uint64(abs(rr))*uint64(abs(rr))+uint64(abs(ii))*uint64(abs(ii));
            maximumSquare=max(maximumSquare,fullPower);
            if dropBits>0
                powerQ(user,code)=round_shift_unsigned(fullPower,dropBits);
            elseif dropBits<0
                powerQ(user,code)=bitshift(fullPower,-dropBits);
            else
                powerQ(user,code)=fullPower;
            end
        end
    end
    responseBits=1+ceil(log2(double(maximumResponse)+1));
    squareBits=max(1,ceil(log2(double(maximumSquare)+1)));
end

function shifted = round_shift_unsigned(value,rightShift)
    if rightShift==0, shifted=uint64(value); return; end
    rounding=uint64(2^(rightShift-1));
    shifted=bitshift(uint64(value)+rounding,-rightShift);
end

function W = normalized_precoder(codebookReal,codebookImag,codeEnergy,codes)
    W=double(codebookReal(:,codes))+1j*double(codebookImag(:,codes));
    W=W.*(1./sqrt(double(codeEnergy(codes))));
end

function [outReal,outImag] = ternary_payload_synthesis(Wr,Wi,sr,si,gainQ15)
    [Nt,K]=size(Wr); Nsym=size(sr,2); outReal=zeros(Nt,Nsym,'int32'); outImag=zeros(Nt,Nsym,'int32');
    for symbol=1:Nsym
        for antenna=1:Nt
            ar=int64(0); ai=int64(0);
            for stream=1:K
                xr=int64(sr(stream,symbol))*int64(gainQ15(stream)); xi=int64(si(stream,symbol))*int64(gainQ15(stream));
                wr=int64(Wr(antenna,stream)); wi=int64(Wi(antenna,stream)); ar=ar+wr*xr-wi*xi; ai=ai+wr*xi+wi*xr;
            end
            outReal(antenna,symbol)=int32(ar); outImag(antenna,symbol)=int32(ai);
        end
    end
end

function [payloadReal,payloadImag] = deterministic_qpsk(K,Nsym)
    mapReal=int8([1,-1,-1,1]); mapImag=int8([1,1,-1,-1]);
    payloadReal=zeros(K,Nsym,'int8'); payloadImag=zeros(K,Nsym,'int8'); symbol=0:Nsym-1;
    for stream=1:K
        phaseIndex=mod((2*stream-1)*symbol+stream*(stream-1)/2,4)+1;
        payloadReal(stream,:)=mapReal(phaseIndex); payloadImag(stream,:)=mapImag(phaseIndex);
    end
end

function [realQ,imagQ,info] = normalized_16qam_q8(K,T,seed)
% Uniform square 16-QAM: E{|s|^2}=1 after division by sqrt(10).
    previousRng=rng; cleanup=onCleanup(@() rng(previousRng)); %#ok<NASGU>
    rng(seed,'twister'); levels=[-3,-1,1,3];
    realLevel=levels(randi(4,K,T)); imagLevel=levels(randi(4,K,T));
    idealReal=realLevel/sqrt(10); idealImag=imagLevel/sqrt(10);
    q8Scale=127;
    realQ=int8(max(-127,min(127,round(idealReal*q8Scale))));
    imagQ=int8(max(-127,min(127,round(idealImag*q8Scale))));
    reconstructed=(double(realQ)+1j*double(imagQ))/q8Scale;
    ideal=idealReal+1j*idealImag;
    info=struct('seed',seed,'normalization',sqrt(10),'q8Scale',q8Scale, ...
        'integerLevels',unique(double(realQ(:))).', ...
        'idealAveragePower',mean(abs(ideal(:)).^2), ...
        'quantizedAveragePower',mean(abs(reconstructed(:)).^2), ...
        'inputEvm',norm(reconstructed(:)-ideal(:))/norm(ideal(:)));
end

function [outReal,outImag,info] = ternary_16qam_synthesis(Wr,Wi,dataRealQ8,dataImagQ8,gainQ,gainFractionBits)
% Fixed-point complex MAC for W*diag(gain)*S. Inputs are int8; ternary
% coefficients use add/subtract/zero; gain mantissas are unsigned integers.
    [Nt,K]=size(Wr); T=size(dataRealQ8,2);
    assert(isequal(size(Wi),[Nt,K]) && isequal(size(dataRealQ8),[K,T]));
    gainQ=uint16(gainQ(:).'); maximumInput=max(abs(double([dataRealQ8(:);dataImagQ8(:)])));
    coefficientLoad=abs(double(Wr))+abs(double(Wi));
    antennaBound=coefficientLoad*double(gainQ(:))*maximumInput;
    worstBound=max(antennaBound); requiredBits=1+ceil(log2(worstBound+1));
    assert(requiredBits<=16,'Stage-3 output exceeds the intended signed-16 container.');
    outReal=zeros(Nt,T,'int16'); outImag=zeros(Nt,T,'int16');
    blockLength=2048; observed=0; saturationCount=0;
    for first=1:blockLength:T
        columns=first:min(first+blockLength-1,T); count=numel(columns);
        accumulatorReal=zeros(Nt,count,'int32'); accumulatorImag=zeros(Nt,count,'int32');
        for stream=1:K
            driveReal=int32(dataRealQ8(stream,columns))*int32(gainQ(stream));
            driveImag=int32(dataImagQ8(stream,columns))*int32(gainQ(stream));
            wr=int32(Wr(:,stream)); wi=int32(Wi(:,stream));
            accumulatorReal=accumulatorReal+wr.*driveReal-wi.*driveImag;
            accumulatorImag=accumulatorImag+wr.*driveImag+wi.*driveReal;
        end
        blockMaximum=max(abs(double([accumulatorReal(:);accumulatorImag(:)])));
        observed=max(observed,blockMaximum);
        saturationCount=saturationCount+nnz(accumulatorReal>32767 | accumulatorReal<-32768) ...
            +nnz(accumulatorImag>32767 | accumulatorImag<-32768);
        outReal(:,columns)=int16(accumulatorReal); outImag(:,columns)=int16(accumulatorImag);
    end
    observedBits=1+ceil(log2(observed+1));
    info=struct('streams',K,'samples',T,'inputBits',8,'gainFractionBits',gainFractionBits, ...
        'gainActiveBits',ceil(log2(double(max(gainQ))+1)), ...
        'driveProductSignedBits',1+ceil(log2(maximumInput*double(max(gainQ))+1)), ...
        'worstCaseBound',worstBound,'requiredSignedBits',requiredBits, ...
        'observedMaximum',observed,'observedSignedBits',observedBits, ...
        'outputScale',1/(127*2^gainFractionBits), ...
        'saturationCount',saturationCount,'blockLength',blockLength);
end

function sumRate = calculate_sum_rate(H,W,noiseW,pStreamW)
    effective=H*W; desired=abs(diag(effective)).^2*pStreamW; total=sum(abs(effective).^2,2)*pStreamW;
    interference=max(total-desired,0); sinr=desired./(interference+noiseW); sumRate=sum(log2(1+sinr));
end
