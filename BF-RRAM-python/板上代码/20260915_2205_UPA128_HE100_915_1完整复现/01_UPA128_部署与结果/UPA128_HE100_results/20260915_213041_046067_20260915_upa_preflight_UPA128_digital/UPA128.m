%% 128UPA: 16-by-8 UPA in-memory beamforming with an FPGA fixed-point datapath
% Horizontal elements: 16; vertical elements: 8; total antennas: 128.
%
% This is a self-contained, single-special-sample FPGA model. The user
% geometry, LOS/NLOS states, multipath offsets, powers, delays and phases
% are deterministic. It does NOT contain RRAM
% conductance, programming variation, line resistance, DAC or ADC circuits.
%
% Mode 1 (channel query):
%   8-bit signed channel I/Q -> ternary 1-bit codebook -> integer complex MAC
%   -> fixed-point power -> fixed-point SLNR user/codeword assignment.
%
% Mode 2 (payload synthesis):
%   fixed-point QPSK stream drives -> the SAME selected ternary columns
%   -> integer antenna-domain I/Q samples.
%
% The proposed codebook is jointly fitted on the 2-D visible UPA field.
% Every REAL and IMAGINARY codebook entry belongs to {-1,0,+1}.  The two
% components are stored as two signed 2-bit FPGA planes.  No Kronecker
% product of two independently quantized 1-D codebooks is used.
%
% MATLAB file identifiers cannot start with a digit. This requested source
% is therefore mirrored byte-for-byte as UPA128.m for execution:
%       run('UPA128.m')

clearvars; close all; clc;

%% ---------------- Configuration ----------------
Nh = 16;                    % horizontal elements (y axis)
Nv = 8;                     % vertical elements (z axis)
Nt = Nh*Nv;                 % 128 antennas
Nc = Nt;                    % 128 stored codewords
B = 16;                     % fixed candidate users
K = 8;                      % simultaneously selected streams
Nsym = 128;                 % QPSK symbols synthesized per stream
Alpha = 0.95;               % mild response-exclusion factor for eight streams
minRelativeBeamPower = 0.25;% reject sidelobe-only user/codeword matches
SwapPass = 1;               % one deterministic user-swap pass

channelBits = 8;            % signed channel mantissa: [-127,+127]
gainFracBits = 15;          % unsigned column gain in Q1.15
powerDropBits = 16;         % Q30 power -> Q14 power for selection
slnrBits = 32;              % unsigned SLNR word
slnrFracBits = 12;          % SLNR Q20.12 (range about 0--1.05e6)

fc = 3.5e9;
BW = 20e6;
NFdB = 9;
PtxdBm = 30;
PtxW = 10^((PtxdBm-30)/10);
PstreamW = PtxW/K;
noiseDbm = -174 + 10*log10(BW) + NFdB;
noiseW = 10^((noiseDbm-30)/10);

channelCfg = struct('hBS',20,'elementExponent',1, ...
    'losMask',logical([0 1 1 1 0 1 0 1 1 0 1 1 1 0 1 1]));

% Twelve terminals are on the ground and four are elevated, but every
% terminal remains below the 20-m wall-mounted UPA. The geometry deliberately
% includes sector-edge, central, near/far and similar-azimuth cases.
userPositions = [ ...
     35,  -42,  0.0; ... % sector edge, near, NLOS
     50,   20,  0.0; ...
     65,  -55,  0.0; ...
     78,    5,  0.0; ...
     92,   90,  0.0; ... % opposite sector edge, NLOS
    110, -120,  0.0; ...
    125,  -20,  0.0; ...
    140,   55,  0.0; ...
    158, -105,  0.0; ...
    172,   10,  0.0; ...
    192,  150,  0.0; ...
    215, -145,  0.0; ...
     58,   -5,  4.0; ... % elevated users
     98,   35,  7.0; ...
    150,  -50, 11.0; ...
    205,   95, 15.0];
bsPosition = [0,0,channelCfg.hBS];

assert(Nh==16 && Nv==8 && Nt==128 && Nc==128);
assert(channelBits==8,'This file requires an 8-bit channel output.');

scriptPath = mfilename('fullpath');
if isempty(scriptPath), workDir = pwd; else, workDir = fileparts(scriptPath); end
cacheFile = fullfile(workDir,'128UPA_ADCB_cache.mat');

%% ---------------- 16-by-8 UPA and proposed 1-bit codebook ----------------
% The array lies in the y-z plane. Horizontal index varies fastest:
%   antenna = h + (v-1)*Nh, codeword = h + (v-1)*Nh.
hIndex = ((0:Nh-1)-(Nh-1)/2).';
vIndex = ((0:Nv-1)-(Nv-1)/2).';
[ih,iv] = ndgrid(hIndex,vIndex);
arrayPosLambda = [zeros(Nt,1),0.5*ih(:),0.5*iv(:)];

uH = -1 + 2*(0:Nh-1)/Nh;
uV = -1 + 2*(0:Nv-1)/Nv;
Dh = exp(-1j*pi*hIndex*uH);
Dv = exp(-1j*pi*vIndex*uV);
DFT2D = kron(Dv,Dh);
[uHg,uVg] = ndgrid(uH,uV);

% Verify horizontal-fast Kronecker ordering against the direct UPA formula.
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
    codebook1bit = cached.codebook1bit;
    fitInfo = cached.fitInfo;
    fprintf('Loaded verified 16-by-8 ADCB cache: %s\n',cacheFile);
else
    obsAxis = linspace(-0.98,0.98,fitCfg.observationAxis);
    [obsH,obsV] = ndgrid(obsAxis,obsAxis);
    visibleObs = obsH.^2 + obsV.^2 < 1;
    obsH = obsH(visibleObs).';
    obsV = obsV(visibleObs).';
    elementField = sqrt(max(1-obsH.^2-obsV.^2,0)).^fitCfg.elementExponent;
    observation = exp(-1j*pi*(ih(:)*obsH + iv(:)*obsV))/sqrt(Nt);
    observation = observation.*elementField;
    fprintf('Joint 2-D ADCB fit: %d antennas, %d codewords, %d visible observations.\n', ...
        Nt,Nc,size(observation,2));
    [codebook1bit,fitInfo] = fit_proposed_1bit_codebook(observation,DFT2D,fitCfg);
    fitCfgSaved = fitCfg;
    save(cacheFile,'fitCfgSaved','codebook1bit','fitInfo','-v7');
end

allowed = [-1,0,1];
assert(all(ismember(real(codebook1bit(:)),allowed)), ...
    'The real codebook plane is not ternary.');
assert(all(ismember(imag(codebook1bit(:)),allowed)), ...
    'The imaginary codebook plane is not ternary.');
assert(all(sum(abs(codebook1bit).^2,1)>0),'A zero codeword was produced.');

% Native FPGA ROM values. No codebook coefficient quantizer is applied.
codebookReal = int8(real(codebook1bit));
codebookImag = int8(imag(codebook1bit));
codeEnergy = uint16(sum(double(codebookReal).^2+double(codebookImag).^2,1));
columnGainQ15 = uint16(round((1./sqrt(double(codeEnergy)))*2^gainFracBits));
assert(all(columnGainQ15>0));

% Only propagating DFT-labelled directions can be selected.
visibleCodes = find(uHg(:).^2+uVg(:).^2 < 1-1e-12);
assert(~isempty(visibleCodes));

%% ---------------- Fixed special channel and 8-bit FPGA output --------------
[channelFloat,channelInfo] = deterministic_special_upa_channel( ...
    userPositions,bsPosition,arrayPosLambda,fc,channelCfg);
[channelQ8Real,channelQ8Imag,channelScale] = quantize_channel_q8(channelFloat);
channelQ8 = struct('real',channelQ8Real,'imag',channelQ8Imag, ...
    'scale',channelScale,'bits',channelBits, ...
    'range',int16([-127,127]));

% Explicit files requested by the 8-bit channel interface.
writematrix(channelQ8Real,fullfile(workDir,'128UPA_channel_Q8_real.csv'));
writematrix(channelQ8Imag,fullfile(workDir,'128UPA_channel_Q8_imag.csv'));
channelReconstructed = channelScale*(double(channelQ8Real)+1j*double(channelQ8Imag));
channelQuantizationNRMSE = norm(channelReconstructed-channelFloat,'fro') / ...
    max(norm(channelFloat,'fro'),eps);

assert(isa(channelQ8Real,'int8') && isa(channelQ8Imag,'int8'));
assert(all(double(channelQ8Real(:))>=-127 & double(channelQ8Real(:))<=127));
assert(all(double(channelQ8Imag(:))>=-127 & double(channelQ8Imag(:))<=127));

%% ---------------- Mode 1: FPGA fixed-point channel query ----------------
% The ternary products reduce to add/subtract/zero operations. Accumulators
% are kept in int32 in MATLAB, while the proven worst-case width is 16 bits.
[macReal,macImag] = ternary_complex_mac( ...
    channelQ8Real,channelQ8Imag,codebookReal,codebookImag);
rawMacBound = 2*(2^(channelBits-1)-1)*Nt; % 2*127*128 = 32512
rawMacBits = 1+ceil(log2(double(rawMacBound)+1));
assert(rawMacBits==16);
assert(max(abs(double(macReal(:))))<=rawMacBound);
assert(max(abs(double(macImag(:))))<=rawMacBound);

% Apply Q1.15 reciprocal-norm gains, square exactly, round, then remove 16
% LSBs. The resulting unsigned score has 14 fractional power bits.
[beamPowerQ,normalizedResponseRealQ15,normalizedResponseImagQ15] = ...
    normalized_power_fixed(macReal,macImag,columnGainQ15,powerDropBits);
assert(isa(beamPowerQ,'uint64'));

noisePowerQ = uint64(max(1,round((noiseW/PstreamW) / ...
    max(channelScale^2,realmin) * 2^(2*gainFracBits-powerDropBits))));

powerVisible = beamPowerQ(:,visibleCodes);
[selectedUsers,selectedLocalCodes,slnrScore,slnrQ] = ...
    fixed_slnr_swap_select(powerVisible,K,Alpha,noisePowerQ, ...
    SwapPass,slnrBits,slnrFracBits,minRelativeBeamPower);
selectedCodes = visibleCodes(selectedLocalCodes);
assert(numel(unique(selectedUsers))==K && numel(unique(selectedCodes))==K);
finalMetricQ = fixed_slnr_metric(powerVisible(selectedUsers,:),noisePowerQ, ...
    slnrBits,slnrFracBits);
slnrSaturationCount = nnz(finalMetricQ==uint32(2^slnrBits-1));
assert(slnrSaturationCount==0, ...
    'The Q20.12 SLNR word saturated; revise its integer/fraction split.');

selectedDirections = [uHg(selectedCodes),uVg(selectedCodes)];
selectedPower = zeros(K,1,'uint64');
for k = 1:K
    selectedPower(k) = beamPowerQ(selectedUsers(k),selectedCodes(k));
end

selectionTable = table((1:K).',selectedUsers(:),selectedCodes(:), ...
    userPositions(selectedUsers,1),userPositions(selectedUsers,2), ...
    userPositions(selectedUsers,3), ...
    selectedDirections(:,1),selectedDirections(:,2),selectedPower,slnrQ(:), ...
    'VariableNames',{'Stream','User','Codeword','UserX_m','UserY_m','UserZ_m', ...
    'HorizontalDirectionCosine','VerticalDirectionCosine', ...
    'BeamPowerQ14','SLNR_Q20_12'});
disp(selectionTable);

%% ---------------- Mode 2: fixed-point payload synthesis ----------------
% QPSK I/Q signs are exactly +/-1. Per-column Q1.15 gains are applied to
% the K input ports; the stored antenna/codeword coefficients remain ternary.
[payloadReal,payloadImag] = deterministic_qpsk(K,Nsym);
selectedGainQ15 = columnGainQ15(selectedCodes);
[antennaRealQ15,antennaImagQ15] = ternary_payload_synthesis( ...
    codebookReal(:,selectedCodes),codebookImag(:,selectedCodes), ...
    payloadReal,payloadImag,selectedGainQ15);

synthesisBound = 2*K*2^gainFracBits;
synthesisBits = 1+ceil(log2(synthesisBound+1));
assert(synthesisBits==21);
assert(max(abs(double(antennaRealQ15(:))))<=synthesisBound);
assert(max(abs(double(antennaImagQ15(:))))<=synthesisBound);
antennaFloat = (double(antennaRealQ15)+1j*double(antennaImagQ15))/2^gainFracBits;

% Floating-point link check uses the unquantized channel and the same
% selected ternary columns with their unit-norm column gains.
precoder = double(codebookReal(:,selectedCodes)) + ...
    1j*double(codebookImag(:,selectedCodes));
precoder = precoder.*(1./sqrt(double(codeEnergy(selectedCodes))));
sumRate = calculate_sum_rate(channelFloat(selectedUsers,:),precoder,noiseW,PstreamW);

%% ---------------- Results and diagnostics ----------------
fpgaFormat = struct( ...
    'channel','signed int8 I/Q, symmetric range [-127,127]', ...
    'codebook','signed ternary I/Q planes, values {-1,0,+1}', ...
    'rawComplexMac',sprintf('signed %d-bit bound, int32 simulation container',rawMacBits), ...
    'columnGain','unsigned Q1.15', ...
    'power','unsigned Q14 after 16-bit right shift, uint64 container', ...
    'slnr','unsigned saturated Q20.12', ...
    'payload','QPSK signed I/Q signs', ...
    'antennaOutput',sprintf('signed %d-bit Q15 bound, int32 simulation container',synthesisBits));

results = struct();
results.configuration = struct('horizontal',Nh,'vertical',Nv,'antennas',Nt, ...
    'codewords',Nc,'visibleCodewords',numel(visibleCodes),'candidateUsers',B, ...
    'selectedStreams',K,'carrierHz',fc,'bandwidthHz',BW, ...
    'baseStationPosition',bsPosition,'specialSample',true, ...
    'groundUsers',nnz(userPositions(:,3)==0),'elevatedUsers',nnz(userPositions(:,3)>0));
results.codebook = struct('real',codebookReal,'imag',codebookImag, ...
    'energy',codeEnergy,'columnGainQ15',columnGainQ15,'fitInfo',fitInfo);
results.channelQ8 = channelQ8;
results.channelInfo = channelInfo;
results.channelQuantizationNRMSE = channelQuantizationNRMSE;
results.query = struct('macReal',macReal,'macImag',macImag, ...
    'normalizedResponseRealQ15',normalizedResponseRealQ15, ...
    'normalizedResponseImagQ15',normalizedResponseImagQ15, ...
    'powerQ14',beamPowerQ,'noisePowerQ14',noisePowerQ, ...
    'selectedUsers',selectedUsers,'selectedCodes',selectedCodes, ...
    'selectedDirections',selectedDirections,'slnrQ20_12',slnrQ, ...
    'finalMetricSaturationCount',slnrSaturationCount,'score',slnrScore);
results.synthesis = struct('payloadReal',payloadReal,'payloadImag',payloadImag, ...
    'antennaRealQ15',antennaRealQ15,'antennaImagQ15',antennaImagQ15, ...
    'antennaFloat',antennaFloat,'sumRateBpsHz',sumRate);
results.fpgaFormat = fpgaFormat;
save(fullfile(workDir,'128UPA_results.mat'),'results','-v7.3');
writetable(selectionTable,fullfile(workDir,'128UPA_selection.csv'));
userTable = table((1:B).',userPositions(:,1),userPositions(:,2),userPositions(:,3), ...
    channelInfo.isLOS(:),ismember((1:B).',selectedUsers(:)), ...
    'VariableNames',{'User','x_m','y_m','z_m','LOS','Selected'});
writetable(userTable,fullfile(workDir,'128UPA_special_users.csv'));

fprintf('\n=== 128UPA fixed-point IM-BF complete ===\n');
fprintf('Array: %d horizontal x %d vertical = %d antennas.\n',Nh,Nv,Nt);
fprintf('Special sample: %d ground and %d elevated users; UPA centre z=%.1f m.\n', ...
    nnz(userPositions(:,3)==0),nnz(userPositions(:,3)>0),bsPosition(3));
fprintf('Codebook: %d columns; visible selectable columns: %d.\n',Nc,numel(visibleCodes));
fprintf('Re/Im codebook alphabets: %s / %s.\n', ...
    mat2str(unique(codebookReal(:)).'),mat2str(unique(codebookImag(:)).'));
fprintf('Channel output: signed 8-bit I/Q, shared scale %.6e, NRMSE %.4f.\n', ...
    channelScale,channelQuantizationNRMSE);
fprintf('Raw complex MAC bound: signed %d bit; synthesis bound: signed %d bit.\n', ...
    rawMacBits,synthesisBits);
fprintf('Fixed-point SLNR score: %.4f; floating link sum-rate: %.4f bit/s/Hz.\n', ...
    slnrScore,sumRate);
fprintf('Q20.12 SLNR saturation count in the final K-by-Nvisible map: %d/%d.\n', ...
    slnrSaturationCount,numel(finalMetricQ));
fprintf('Saved Q8 channel CSV files and 128UPA_results.mat in %s\n',workDir);

% Coherent far-field radiation of the eight ACTUALLY selected ADCB columns.
[azimuthGrid,elevationGrid] = meshgrid(-80:0.75:80,-55:0.75:30);
lookDirections = [cosd(elevationGrid(:)).*cosd(azimuthGrid(:)), ...
    cosd(elevationGrid(:)).*sind(azimuthGrid(:)),sind(elevationGrid(:))].';
selectedBeamPower = upa_radiation_power(arrayPosLambda,precoder, ...
    lookDirections,channelCfg.elementExponent);
combinedBeamPower = sum(selectedBeamPower,2)/K;
combinedBeamDb = 10*log10(combinedBeamPower/max(combinedBeamPower)+eps);
beamFloorDb = -32;
beamRadius = max((combinedBeamDb-beamFloorDb)/(0-beamFloorDb),0).^0.72;
beamRadius(combinedBeamDb<beamFloorDb)=NaN;
beamX = reshape(beamRadius.*lookDirections(1,:).',size(azimuthGrid));
beamY = reshape(beamRadius.*lookDirections(2,:).',size(azimuthGrid));
beamZ = reshape(beamRadius.*lookDirections(3,:).',size(azimuthGrid));
beamColour = reshape(max(combinedBeamDb,beamFloorDb),size(azimuthGrid));
beamXForPlot = -beamX; % Display-only reflection: place the aperture at x=200.

sceneFig = figure('Color','w','Units','centimeters','Position',[2 2 24 8.8]);
sceneLayout = tiledlayout(sceneFig,1,2,'Padding','compact','TileSpacing','compact');
sceneAx = nexttile(sceneLayout,1);
draw_special_scene(sceneAx,userPositions,bsPosition,selectedUsers,Nh,Nv);
title(sceneAx,'a  Fixed special sample','FontWeight','normal');

beamAx = nexttile(sceneLayout,2); hold(beamAx,'on');
surf(beamAx,beamXForPlot,beamY,beamZ,beamColour,'EdgeColor','none', ...
    'FaceColor','interp','FaceLighting','gouraud');
% A dark panel on the +x side sits behind the -x-facing phase centre.
patch(beamAx,[0.035 0.035 0.035 0.035],[-0.22 0.22 0.22 -0.22], ...
    [-0.18 -0.18 0.18 0.18],[0.08 0.09 0.11], ...
    'EdgeColor','none','FaceAlpha',1);
axis(beamAx,'equal'); axis(beamAx,'off');
xlim(beamAx,[-1.0 0.08]); ylim(beamAx,[-0.90 0.90]); zlim(beamAx,[-0.85 0.65]);
view(beamAx,[-90 12]); camproj(beamAx,'perspective');
colormap(beamAx,turbo(220)); clim(beamAx,[beamFloorDb 0]);
camlight(beamAx,'headlight'); material(beamAx,'dull');
title(beamAx,'b  Eight selected 1-bit beams','FontWeight','normal');
set(findall(sceneFig,'Type','axes'),'FontName','Arial','FontSize',9, ...
    'TickDir','out','Box','off');
try
    exportgraphics(sceneFig,fullfile(workDir,'128UPA_special_sample.png'),'Resolution',500);
catch exportError
    warning('UPA128:ExportSkipped','Scene export skipped: %s',exportError.message);
end

% Separate fixed-point diagnostic; it is not the manuscript-style scene.
diagFig = figure('Color','w','Units','centimeters','Position',[2 2 17 7.5]);
diagLayout = tiledlayout(diagFig,1,2,'Padding','compact','TileSpacing','compact');
queryAx = nexttile(diagLayout,1);
imagesc(queryAx,visibleCodes,1:B,10*log10(double(powerVisible)+1));
hold(queryAx,'on');
scatter(queryAx,selectedCodes,selectedUsers,42,'o','MarkerFaceColor','none', ...
    'MarkerEdgeColor',[0.85 0.20 0.12],'LineWidth',1.0);
xlabel(queryAx,'Global codeword index'); ylabel(queryAx,'User index');
title(queryAx,'a  Fixed-point query power','FontWeight','normal');
cb = colorbar(queryAx); cb.Label.String='Power word (dB)';
antennaAx = nexttile(diagLayout,2);
antennaPlane = reshape(abs(antennaFloat(:,1)),[Nh,Nv]);
imagesc(antennaAx,1:Nh,1:Nv,antennaPlane.'); axis(antennaAx,'xy');
xlabel(antennaAx,'Horizontal element'); ylabel(antennaAx,'Vertical element');
title(antennaAx,'b  Synthesized antenna magnitude','FontWeight','normal');
cb = colorbar(antennaAx); cb.Label.String='Magnitude';
colormap(queryAx,turbo(180)); colormap(antennaAx,turbo(180));
set(findall(diagFig,'Type','axes'),'FontName','Arial','FontSize',9, ...
    'TickDir','out','Box','off');
try
    exportgraphics(diagFig,fullfile(workDir,'128UPA_fixedpoint.png'),'Resolution',400);
catch exportError
    warning('UPA128:ExportSkipped','Diagnostic export skipped: %s',exportError.message);
end

%% ======================== Local functions ===============================
function [Z,info] = fit_proposed_1bit_codebook(A,D,cfg)
% Joint 2-D MM fit using the proposed sparse complex alphabet projection.
    alphabet = [0;1;-1;1j;-1j;1+1j;1-1j;-1+1j;-1-1j];
    [N,~] = size(D);
    assert(size(A,1)==N);
    targetField = A'*D;
    targetGram = D'*D;
    targetGram = (targetGram+targetGram')/2;
    AA = A*A'; AA = (AA+AA')/2;
    AF = A*targetField;
    W = D;
    Z = project_sparse_alphabet(W,alphabet,cfg.lambda,cfg.rho);
    objective = zeros(cfg.maxIter,1);
    curvature = zeros(cfg.maxIter,1);
    mu = cfg.mu0;
    for iteration = 1:cfg.maxIter
        Wold = W;
        gradient = 4*W*(W'*W-targetGram);
        gramOld = gram_loss(W,targetGram);
        muTrial = mu;
        while true
            lhsMatrix = AA+(cfg.rho/2+cfg.gamma*muTrial/2)*eye(N);
            rhsMatrix = AF+(cfg.rho/2)*Z+(cfg.gamma*muTrial/2)*W ...
                -2*cfg.gamma*W*(W'*W-targetGram);
            candidate = lhsMatrix\rhsMatrix;
            delta = candidate-W;
            majorizer = gramOld+real(sum(conj(gradient(:)).*delta(:))) ...
                +0.5*muTrial*norm(delta,'fro')^2;
            if gram_loss(candidate,targetGram)<=majorizer+1e-12, break; end
            muTrial = muTrial*cfg.backtrack;
        end
        W = candidate;
        mu = muTrial;
        Z = project_sparse_alphabet(W,alphabet,cfg.lambda,cfg.rho);
        objective(iteration) = norm(A'*W-targetField,'fro')^2 ...
            +cfg.gamma*gram_loss(W,targetGram) ...
            +0.5*cfg.rho*norm(W-Z,'fro')^2+cfg.lambda*nnz(Z);
        curvature(iteration) = mu;
        relativeChange = norm(W-Wold,'fro')/max(1,norm(Wold,'fro'));
        if relativeChange<cfg.tol
            objective = objective(1:iteration);
            curvature = curvature(1:iteration);
            break;
        end
    end
    info = struct('objective',objective,'curvature',curvature, ...
        'iterations',numel(objective), ...
        'relativeFieldError',norm(A'*Z-targetField,'fro')/max(norm(targetField,'fro'),eps), ...
        'relativeGramError',norm(Z'*Z-targetGram,'fro')/max(norm(targetGram,'fro'),eps), ...
        'nonzeroFraction',nnz(Z)/numel(Z));
end

function Z = project_sparse_alphabet(W,alphabet,lambda,rho)
    Z = zeros(size(W));
    bestCost = inf(size(W));
    for k = 1:numel(alphabet)
        a = alphabet(k);
        cost = 0.5*rho*abs(W-a).^2+lambda*(a~=0);
        take = cost<bestCost;
        bestCost(take)=cost(take);
        Z(take)=a;
    end
end

function value = gram_loss(W,targetGram)
    errorMatrix = W'*W-targetGram;
    value = real(sum(abs(errorMatrix(:)).^2));
end

function [H,info] = deterministic_special_upa_channel(pos,bs,arrayPos,fc,cfg)
% Fixed four-path UMi-inspired sample; no random number is used anywhere.
% Path 1 follows the geometric user direction. Paths 2--4 give prescribed
% angular/delay structure, so the example contains reproducible multipath.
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
    baseAzOffset=[0,6,-11,17];
    baseElOffset=[0,2.5,-3.5,5.0];
    for user=1:B
        pathLossDb(user)=umi_pathloss_deterministic(distance2D(user), ...
            distance3D(user),fc,bs(3),max(pos(user,3),1.5),isLOS(user));
        beta=10^(-pathLossDb(user)/10);
        if isLOS(user)
            powers=[0.74,0.14,0.08,0.04];
            angularScale=0.72;
        else
            powers=[0.48,0.27,0.16,0.09];
            angularScale=1.15;
        end
        directionSign=1-2*mod(user,2);
        azPath=azimuth(user)+directionSign*angularScale*baseAzOffset;
        elPath=elevation(user)+angularScale*baseElOffset.*[1,directionSign,1,directionSign];
        delays=[0,45+0.7*user,125+1.1*user,260+1.7*user]*1e-9;
        row=zeros(1,Nt);
        for path=1:4
            steering=upa_channel_row(arrayPos,azPath(path),elPath(path),cfg.elementExponent);
            deterministicPhase=2*pi*mod(0.173*user+0.271*path+0.037*user*path,1);
            propagationPhase=-2*pi*fc*(distance3D(user)/c0+delays(path));
            coefficient=sqrt(beta*Nt*powers(path)) ...
                *exp(1j*(propagationPhase+deterministicPhase));
            row=row+coefficient*steering;
        end
        H(user,:)=row;
        pathAzEl{user}=[azPath(:),elPath(:)];
        pathPower{user}=powers;
        pathDelay{user}=delays;
    end
    info=struct('pos',pos,'baseStation',bs,'distance2D',distance2D, ...
        'distance3D',distance3D,'azimuthDeg',azimuth,'elevationDeg',elevation, ...
        'height',pos(:,3),'isLOS',isLOS,'pathLossDb',pathLossDb, ...
        'pathAzEl',{pathAzEl},'pathPower',{pathPower},'pathDelaySec',{pathDelay}, ...
        'deterministic',true);
end

function row = upa_channel_row(arrayPos,azimuth,elevation,elementExponent)
    u = [cosd(elevation)*cosd(azimuth); ...
         cosd(elevation)*sind(azimuth);sind(elevation)];
    row = exp(1j*2*pi*(arrayPos*u)).'/sqrt(size(arrayPos,1));
    if elementExponent>0, row=row*max(u(1),0)^elementExponent; end
end

function loss = umi_pathloss_deterministic(d2D,d3D,fc,hBS,hUT,isLOS)
    c0=3e8; fcGHz=fc/1e9;
    d2D=max(d2D,10); d3D=max(d3D,10);
    breakPoint=4*max(hBS-1,0.1)*max(hUT-1,0.1)*fc/c0;
    los1=32.4+21*log10(d3D)+20*log10(fcGHz);
    los2=32.4+40*log10(d3D)+20*log10(fcGHz) ...
        -9.5*log10(breakPoint^2+(hBS-hUT)^2);
    losLoss=los1*(d2D<=breakPoint)+los2*(d2D>breakPoint);
    if isLOS
        loss=losLoss;
    else
        nlos=35.3*log10(d3D)+22.4+21.3*log10(fcGHz)-0.3*(hUT-1.5);
        loss=max(losLoss,nlos);
    end
end

function [realQ,imagQ,scale] = quantize_channel_q8(H)
% One shared symmetric block scale; stored channel outputs are true int8.
    maxInteger=127;
    peak=max(abs([real(H(:));imag(H(:))]));
    scale=max(peak/maxInteger,realmin);
    realQ=int8(min(max(round(real(H)/scale),-maxInteger),maxInteger));
    imagQ=int8(min(max(round(imag(H)/scale),-maxInteger),maxInteger));
end

function [outReal,outImag] = ternary_complex_mac(Hr,Hi,Wr,Wi)
% Exact integer complex MAC. Products by {-1,0,+1} map to add/subtract/mux.
    [B,Nt]=size(Hr); Nc=size(Wr,2);
    assert(isequal(size(Hi),[B,Nt]) && isequal(size(Wr),[Nt,Nc]));
    outReal=zeros(B,Nc,'int32'); outImag=zeros(B,Nc,'int32');
    for user=1:B
        for code=1:Nc
            accReal=int32(0); accImag=int32(0);
            for antenna=1:Nt
                hr=int32(Hr(user,antenna)); hi=int32(Hi(user,antenna));
                wr=int32(Wr(antenna,code)); wi=int32(Wi(antenna,code));
                accReal=accReal+hr*wr-hi*wi;
                accImag=accImag+hr*wi+hi*wr;
            end
            outReal(user,code)=accReal; outImag(user,code)=accImag;
        end
    end
end

function [powerQ,responseRealQ15,responseImagQ15] = ...
        normalized_power_fixed(macReal,macImag,gainQ15,dropBits)
% Preserve the Q1.15 normalized response through squaring, then round-shift.
    [B,Nc]=size(macReal);
    responseRealQ15=zeros(B,Nc,'int64');
    responseImagQ15=zeros(B,Nc,'int64');
    powerQ=zeros(B,Nc,'uint64');
    rounding=uint64(2^(dropBits-1));
    for user=1:B
        for code=1:Nc
            yr=int64(macReal(user,code))*int64(gainQ15(code));
            yi=int64(macImag(user,code))*int64(gainQ15(code));
            responseRealQ15(user,code)=yr;
            responseImagQ15(user,code)=yi;
            ar=uint64(abs(yr)); ai=uint64(abs(yi));
            fullPower=ar.*ar+ai.*ai;
            powerQ(user,code)=bitshift(fullPower+rounding,-dropBits);
        end
    end
end

function [users,codes,totalScore,chosenMetricQ] = fixed_slnr_swap_select( ...
        powerQ,K,Alpha,noiseQ,maxPass,metricBits,metricFracBits,minRelativePower)
% All assignment decisions use the saturated integer SLNR metric.
    [B,Nc]=size(powerQ);
    assert(K<=B && K<=Nc);
    strongest=max(powerQ,[],2);
    [~,order]=sort(strongest,'descend');
    users=order(1:K).';
    [codes,totalScore,chosenMetricQ]=assign_fixed_codes( ...
        powerQ,users,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower);
    for pass=1:max(0,round(maxPass))
        improved=false;
        for position=1:K
            alternatives=setdiff(1:B,users,'stable');
            bestUsers=users; bestCodes=codes; bestScore=totalScore;
            bestMetric=chosenMetricQ;
            for candidate=alternatives
                trial=users; trial(position)=candidate;
                [trialCodes,trialScore,trialMetric]=assign_fixed_codes( ...
                    powerQ,trial,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower);
                if trialScore>bestScore+1e-12
                    bestUsers=trial; bestCodes=trialCodes;
                    bestScore=trialScore; bestMetric=trialMetric;
                end
            end
            if bestScore>totalScore+1e-12
                users=bestUsers; codes=bestCodes; totalScore=bestScore;
                chosenMetricQ=bestMetric; improved=true;
            end
        end
        if ~improved, break; end
    end
end

function [codes,totalScore,selectedMetric] = assign_fixed_codes( ...
        powerQ,users,Alpha,noiseQ,metricBits,metricFracBits,minRelativePower)
    selectedPower=powerQ(users,:);
    [K,Nc]=size(selectedPower);
    metric=fixed_slnr_metric(selectedPower,noiseQ,metricBits,metricFracBits);
    relativeScale=uint64(2^16);
    relativeThresholdQ=uint64(round(minRelativePower*double(relativeScale)));
    eligible=false(K,Nc);
    for row=1:K
        rowPeak=max(selectedPower(row,:));
        eligible(row,:)=selectedPower(row,:)*relativeScale>=rowPeak*relativeThresholdQ;
    end
    codes=ones(1,K); selectedMetric=zeros(1,K,'uint32');
    openUser=true(1,K); usedCode=false(1,Nc); available=true(1,Nc);
    alphaScale=uint64(2^15);
    alphaSquaredQ=uint64(round(Alpha^2*double(alphaScale)));
    for assignment=1:K
        masked=double(metric);
        masked(~openUser,:)=-inf; masked(:,~available)=-inf; masked(~eligible)=-inf;
        [bestValue,index]=max(masked(:));
        if ~isfinite(bestValue)
            available=~usedCode;
            if ~any(available), available(:)=true; end
            masked=double(metric);
            masked(~openUser,:)=-inf; masked(:,~available)=-inf; masked(~eligible)=-inf;
            [bestValue,index]=max(masked(:));
            if ~isfinite(bestValue)
                % Constraint fallback only if uniqueness exhausts every
                % main-lobe candidate for the still-open users.
                masked=double(metric);
                masked(~openUser,:)=-inf; masked(:,~available)=-inf;
                [~,index]=max(masked(:));
            end
        end
        [row,column]=ind2sub([K,Nc],index);
        codes(row)=column;
        selectedMetric(row)=metric(row,column);
        openUser(row)=false; usedCode(column)=true;
        if selectedPower(row,column)>0
            lhs=selectedPower(row,:)*alphaScale;
            rhs=selectedPower(row,column)*alphaSquaredQ;
            available(lhs>=rhs)=false;
        end
        available(usedCode)=false;
        if ~any(available) && any(openUser)
            available=~usedCode;
            if ~any(available), available(:)=true; end
        end
    end
    totalScore=sum(log2(1+double(selectedMetric)/2^metricFracBits));
end

function metricQ = fixed_slnr_metric(powerQ,noiseQ,metricBits,metricFracBits)
% Unsigned, saturated Q20.12 divider output. Integer division floors results.
    [K,Nc]=size(powerQ);
    metricQ=zeros(K,Nc,'uint32');
    fractionScale=uint64(2^metricFracBits);
    maximum=uint64(2^metricBits-1);
    columnTotal=sum(powerQ,1);
    for row=1:K
        for column=1:Nc
            signal=powerQ(row,column);
            leakage=columnTotal(column)-signal;
            denominator=max(leakage+noiseQ,uint64(1));
            quotient=idivide(signal*fractionScale,denominator,'floor');
            metricQ(row,column)=uint32(min(quotient,maximum));
        end
    end
end

function [outReal,outImag] = ternary_payload_synthesis( ...
        Wr,Wi,payloadReal,payloadImag,gainQ15)
% Reverse operation on the selected ports; output remains Q15 integer data.
    [Nt,K]=size(Wr); Nsym=size(payloadReal,2);
    assert(isequal(size(Wi),[Nt,K]) && isequal(size(payloadImag),[K,Nsym]));
    driveReal=zeros(K,Nsym,'int32'); driveImag=zeros(K,Nsym,'int32');
    for stream=1:K
        driveReal(stream,:)=int32(payloadReal(stream,:))*int32(gainQ15(stream));
        driveImag(stream,:)=int32(payloadImag(stream,:))*int32(gainQ15(stream));
    end
    outReal=zeros(Nt,Nsym,'int32'); outImag=zeros(Nt,Nsym,'int32');
    for antenna=1:Nt
        for symbol=1:Nsym
            accReal=int32(0); accImag=int32(0);
            for stream=1:K
                wr=int32(Wr(antenna,stream)); wi=int32(Wi(antenna,stream));
                dr=driveReal(stream,symbol); di=driveImag(stream,symbol);
                accReal=accReal+wr*dr-wi*di;
                accImag=accImag+wr*di+wi*dr;
            end
            outReal(antenna,symbol)=accReal;
            outImag(antenna,symbol)=accImag;
        end
    end
end

function [payloadReal,payloadImag] = deterministic_qpsk(K,Nsym)
% Fixed, balanced QPSK pattern. Different odd steps prevent identical rows.
    mapReal=int8([1,-1,-1,1]);
    mapImag=int8([1,1,-1,-1]);
    payloadReal=zeros(K,Nsym,'int8');
    payloadImag=zeros(K,Nsym,'int8');
    symbol=0:Nsym-1;
    for stream=1:K
        phaseIndex=mod((2*stream-1)*symbol+stream*(stream-1)/2,4)+1;
        payloadReal(stream,:)=mapReal(phaseIndex);
        payloadImag(stream,:)=mapImag(phaseIndex);
    end
end

function power = upa_radiation_power(arrayPos,W,directions,elementExponent)
% Coherent UPA field; columns of W are independent equal-power streams.
    power=zeros(size(directions,2),size(W,2));
    for first=1:2500:size(directions,2)
        columns=first:min(first+2499,size(directions,2));
        steering=exp(-1j*2*pi*arrayPos*directions(:,columns));
        field=steering'*W;
        if elementExponent>0
            field=field.*max(directions(1,columns),0)'.^elementExponent;
        end
        power(columns,:)=abs(field).^2;
    end
end

function draw_special_scene(ax,pos,bs,selectedUsers,Nh,Nv)
% Wall, ground and enlarged array panel establish a mounted 20-m UPA.
    hold(ax,'on');
    xWall=200;
    plotX=xWall-pos(:,1); % Display transform only; simulation coordinates stay unchanged.
    xMinimum=min(plotX)-15;
    yMinimum=min(pos(:,2))-20; yMaximum=max(pos(:,2))+20;
    patch(ax,[xMinimum,xWall,xWall,xMinimum],[yMinimum,yMinimum,yMaximum,yMaximum], ...
        [0,0,0,0],[0.94 0.95 0.94],'EdgeColor','none','FaceAlpha',0.78);
    [wallY,wallZ]=meshgrid([-32,32],[0,28]);
    wallX=xWall*ones(size(wallY));
    surf(ax,wallX,wallY,wallZ,'FaceColor',[0.88 0.90 0.92], ...
        'EdgeColor',[0.72 0.75 0.78],'LineWidth',0.5,'FaceAlpha',1);

    % The drawn panel is enlarged for scene readability; its phase model
    % still uses the physical half-wavelength positions defined above.
    panelY=linspace(-8,8,Nh);
    panelZ=bs(3)+linspace(-3.5,3.5,Nv);
    [panelYGrid,panelZGrid]=ndgrid(panelY,panelZ);
    [mountY,mountZ]=meshgrid([-9,9],bs(3)+[-4,4]);
    surf(ax,(xWall-0.35)*ones(size(mountY)),mountY,mountZ, ...
        'FaceColor',[0.10 0.12 0.15],'EdgeColor',[0.05 0.05 0.06], ...
        'LineWidth',0.8,'FaceAlpha',1);
    scatter3(ax,(xWall-0.45)*ones(numel(panelYGrid),1),panelYGrid(:),panelZGrid(:), ...
        8,[0.75 0.86 0.94],'filled');

    selected=false(size(pos,1),1); selected(selectedUsers)=true;
    scatter3(ax,plotX(~selected),pos(~selected,2),pos(~selected,3), ...
        30,[0.67 0.71 0.75],'filled','MarkerEdgeColor','w','LineWidth',0.4);
    scatter3(ax,plotX(selected),pos(selected,2),pos(selected,3), ...
        52,[0.00 0.45 0.70],'filled','MarkerEdgeColor','w','LineWidth',0.6);
    % No U1/U2 labels are added: position and selection are conveyed by colour.
    xlabel(ax,'x (m)'); ylabel(ax,'y (m)'); zlabel(ax,'z (m)');
    xlim(ax,[xMinimum,xWall+3]); ylim(ax,[yMinimum,yMaximum]); zlim(ax,[0,28]);
    view(ax,[42 18]); camproj(ax,'orthographic');
    grid(ax,'on');
    set(ax,'GridColor',[0.78 0.80 0.82],'GridAlpha',0.24, ...
        'Color','w','DataAspectRatio',[7,7,1]);
end

function sumRate = calculate_sum_rate(H,W,noiseW,pStreamW)
    receivedPower=abs(H*W).^2;
    sumRate=0;
    for stream=1:size(receivedPower,1)
        signal=pStreamW*receivedPower(stream,stream);
        interference=pStreamW*(sum(receivedPower(stream,:))-receivedPower(stream,stream));
        sumRate=sumRate+log2(1+signal/(interference+noiseW));
    end
end
