%% BF_FPGA.m — 原始归档（与 BF_FPGA_original.m 相同）
% 【不能直接跑】主脚本调用 bit_1_cb，但本文件未提供该函数。
% 【请改跑】BF_FPGA_xilinx.m（已补函数 + 导出 .coe/.mem）
% =============================================================================
% One UMi-SC channel sample. No Monte Carlo and no memristor nonideality.
% Datapath model: ADC registers -> codebook registers -> complex MAC array
% -> power estimator -> fixed-point SLNR swapping.
clear; close all; clc;
rng(1);

%% Parameters
Nt = 128; Nc = 128; B = 16; K = 8;
Alpha = 0.8; SwapPass = 1;
Nb_h = 8; Nb_w = 2; Nb_slnr = 16;
% Nb_h: channel ADC bits; Nb_w: codebook register bits; Nb_slnr: SLNR Q bits
Sg = 0; Rw = 0;           % kept explicit: no memristor variation/parasitics

fc = 3.5e9; BW = 20e6; NF_dB = 9; Ptx_dBm = 30;
Ptx_W = 10.^((Ptx_dBm-30)/10);  Pstream_W = Ptx_W/K;
Noise_dBm = -174 + 10*log10(BW) + NF_dB;
Noise_W = 10.^((Noise_dBm-30)/10);
umi = struct('hBS',10, 'hUT',1.5, 'dMin',10, 'dMax',250, ...
    'sectorDeg',120, 'Lmin',1, 'Lmax',8);

Max_h = 2^(Nb_h-1)-1;
Max_w = 2^(Nb_w-1)-1;


%% Proposed codebook stored as signed real/imaginary FPGA register planes
uGrid = -1 + 2*(0:Nc-1)/Nc;
phase = -pi*(0:Nt-1)'*uGrid;
Scb = max(abs([cos(phase(:)); sin(phase(:))]/sqrt(Nt))) / Max_w;

DFT_ideal = dftmtx(Nt*50)/sqrt(Nt);
DFT_ideal = DFT_ideal(1:Nt,:);
CB = bit_1_cb(DFT_ideal, dftmtx(Nt), struct('lambda',0));
Fq = fpga_store_codebook(CB, Nb_w, Scb);
Fr = Fq.real; Fi = Fq.imag;

%% One channel sample and ADC quantization
[H, info] = umi_sc_channel(B, Nt, fc, umi);
Hq = fpga_adc_quantize(H, Nb_h);
Hr = Hq.real; Hi = Hq.imag; Sh = Hq.scale;

fprintf('Generated UMi users: distance %.1f-%.1f m, LOS %d/%d\n', ...
    min(info.d2D), max(info.d2D), sum(info.isLOS), B);
fprintf('FPGA fixed-point: Nb_h=%d, Nb_w=%d, SLNR=Q%d, Sg=%.1f, Rw=%.1f\n', ...
    Nb_h, Nb_w, Nb_slnr, Sg, Rw);
fprintf('Scale factors: Sh=%.3e, Scb=%.3e\n', Sh, Fq.scale);

%% FPGA datapath: real/imaginary integer MAC and power estimator
pipe = fpga_hf_power_pipeline(Hq, Fq);
Pr = pipe.macReal; Pi = pipe.macImag; P = pipe.power;
noiseInt = fpga_noise_integer(Noise_W, Pstream_W, Sh, Fq.scale);

%% SLNR user/codeword selection
[users, codes, score] = fpga_slnr_swap_select(P, K, Alpha, noiseInt, SwapPass, Nb_slnr);
lin = sub2ind(size(P), users(:), codes(:));
powerInt = P(lin);
powerW = Pstream_W * powerInt * (Sh*Fq.scale)^2;

pairTable = table((1:K).', users(:), codes(:), powerInt(:), powerW(:), ...
    'VariableNames', {'StreamIndex','UserIndex','CodewordIndex', ...
    'IntegerBeamPower','PhysicalBeamPowerW'});
disp(pairTable);
fprintf('SLNR selection score: %.4f\n', score);

WrEval = zeros(Nt, K); WiEval = zeros(Nt, K);
WrEval(:) = Fr(:,codes); WiEval(:) = Fi(:,codes);
Fsel = normalize_columns((WrEval + 1j*WiEval)*Fq.scale);
sumRate = calc_sr(H(users,:), Fsel, Noise_W, Pstream_W);
fprintf('Floating-point sum-rate check: %.4f bps/Hz\n', sumRate);

fpgaResult = struct('selectedUsers',users, 'selectedCodes',codes, ...
    'slnrScore',score, 'sumRate',sumRate, 'P_int',P, 'Pr_int',Pr, ...
    'Pi_int',Pi, 'Hr_int',Hr, 'Hi_int',Hi, 'Fr_int',Fr, 'Fi_int',Fi, ...
    'Sh',Sh, 'Scb',Fq.scale, 'noisePower_int',noiseInt, ...
    'pipelineInfo',pipe.info, 'channelInfo',info);

%% Diagnostic response map
fig = figure('Color','w', 'Units','centimeters', 'Position',[3 3 14 8]);
imagesc(10*log10(P + eps)); hold on;
scatter(codes, users, 70, 'o', 'MarkerFaceColor','none', ...
    'MarkerEdgeColor',[0.85 0.12 0.10], 'LineWidth',1.2);
colormap(parula(160)); cb = colorbar; cb.Label.String = '10log10 integer |HF|^2';
xlabel('Codeword index'); ylabel('User index');
title('BF\_FPGA single-sample response map', 'Interpreter','none');
set(gca, 'FontName','Arial', 'FontSize',9, 'TickDir','out', 'Box','off');
safe_export_figure(fig, 'BF_FPGA_response_map.png', 'Resolution', 600);

%% Local functions
function Hq = fpga_adc_quantize(H, nb)
% ADC front-end: complex channel samples -> signed integer registers.
    maxInt = 2^(nb-1) - 1;
    scale = max(abs([real(H(:)); imag(H(:))])) / maxInt + eps;
    Hq = struct();
    Hq.real = saturate_signed(round(real(H) / scale), nb);
    Hq.imag = saturate_signed(round(imag(H) / scale), nb);
    Hq.scale = scale;
    Hq.bits = nb;
end

function Fq = fpga_store_codebook(CB, nb, scale)
% Codebook ROM/BRAM model: signed real/imaginary planes plus sign bitplanes.
    Fq = struct();
    Fq.real = saturate_signed(round(real(CB)), nb);
    Fq.imag = saturate_signed(round(imag(CB)), nb);
    Fq.scale = scale;
    Fq.bits = nb;
    [Fq.realPosBits, Fq.realNegBits] = signed_bitplanes(Fq.real, nb);
    [Fq.imagPosBits, Fq.imagNegBits] = signed_bitplanes(Fq.imag, nb);
end

function Xq = saturate_signed(X, nb)
% Signed-magnitude range used by the hardware model: [-2^(nb-1)+1, 2^(nb-1)-1].
    lim = 2^(nb-1) - 1;
    X = min(max(X, -lim), lim);
    Xq = int32(X);
end

function [posBits, negBits] = signed_bitplanes(W, nb)
% Differential sign/magnitude storage, analogous to positive/negative arrays.
    [R,C] = size(W);
    magBits = nb - 1;
    posBits = false(R, C, magBits);
    negBits = false(R, C, magBits);
    mag = abs(W);
    for b = 1:magBits
        bitPlane = bitget(mag, b) > 0;
        posBits(:,:,b) = bitPlane & (W > 0);
        negBits(:,:,b) = bitPlane & (W < 0);
    end
end

function pipe = fpga_hf_power_pipeline(Hq, Fq)
% Complex MAC array. Each output uses four signed multipliers and two adders
% per antenna tap, then a square-and-add power estimator.
    Hr = Hq.real; Hi = Hq.imag; Fr = Fq.real; Fi = Fq.imag;
    [B,Nt] = size(Hr);
    Nc = size(Fr, 2);
    macR = zeros(B, Nc, 'int64');
    macI = zeros(B, Nc, 'int64');
    power = zeros(B, Nc);

    for u = 1:B
        for c = 1:Nc
            accR = int64(0);
            accI = int64(0);
            for n = 1:Nt
                hr = int64(Hr(u,n)); hi = int64(Hi(u,n));
                fr = int64(Fr(n,c)); fi = int64(Fi(n,c));
                accR = accR + hr*fr - hi*fi;
                accI = accI + hr*fi + hi*fr;
            end
            macR(u,c) = accR;
            macI(u,c) = accI;
            power(u,c) = accR*accR + accI*accI;
        end
    end

    pipe = struct();
    pipe.macReal = macR;
    pipe.macImag = macI;
    pipe.power = power;
    pipe.info = struct('complexResponses', B*Nc, ...
        'antennaTapsPerResponse', Nt, 'multipliersPerTap', 4, ...
        'accumulatorsPerResponse', 2, 'squarersPerResponse', 2);
end

function noiseInt = fpga_noise_integer(noiseW, pStreamW, hScale, fScale)
% Convert physical noise to the same integer-power domain as |Hq*Fq|^2.
    noiseInt = max(1, round(noiseW / max(pStreamW*(hScale*fScale)^2, eps)));
end

function [users,codes,bestScore] = fpga_slnr_swap_select(P, K, Alpha, noisePower, maxPass, qBits)
    P = max(real(P), 0); P(~isfinite(P)) = 0;
    if K > size(P,1) || K > size(P,2), error('Invalid K.'); end
    [~,ord] = sort(max(P,[],2), 'descend');
    users = ord(1:K).';
    [codes,bestScore] = assign_codes_fixed_metric(P, users, Alpha, noisePower, qBits);

    for pass = 1:max(0,round(maxPass))
        improved = false;
        for pos = 1:K
            rest = setdiff(1:size(P,1), users, 'stable');
            bestLocal = bestScore; uLocal = users; cLocal = codes;
            for cand = rest
                trial = users; trial(pos) = cand;
                [ct,st] = assign_codes_fixed_metric(P, trial, Alpha, noisePower, qBits);
                if st > bestLocal + 1e-10
                    bestLocal = st; uLocal = trial; cLocal = ct;
                end
            end
            if bestLocal > bestScore + 1e-10
                users = uLocal; codes = cLocal; bestScore = bestLocal; improved = true;
            end
        end
        if ~improved, break; end
    end
end

function [codes,totalScore] = assign_codes_fixed_metric(P, users, Alpha, noisePower, qBits)
    Ps = P(users,:);
    [K,Nc] = size(Ps);
    score = slnr_metric_q(Ps, noisePower, qBits);
    codes = ones(1,K); val = zeros(1,K);
    open = true(1,K); used = false(1,Nc); avail = true(1,Nc);
    qScale = 2^qBits;
    alpha2Q = round(Alpha^2 * qScale);

    for t = 1:K
        masked = score;
        masked(~open,:) = -inf; masked(:,~avail) = -inf;
        [best,idx] = max(masked(:));
        if ~isfinite(best)
            avail = ~used; if ~any(avail), avail(:) = true; end
            masked = score; masked(~open,:) = -inf; masked(:,~avail) = -inf;
            [best,idx] = max(masked(:));
        end
        [row,col] = ind2sub([K,Nc], idx);
        codes(row) = col; val(row) = max(best,0);
        open(row) = false; used(col) = true;
        if Ps(row,col) > 0
            avail(Ps(row,:) * qScale >= alpha2Q * Ps(row,col)) = false;
        end
        avail(used) = false;
        if ~any(avail) && any(open)
            avail = ~used; if ~any(avail), avail(:) = true; end
        end
    end
    totalScore = sum(log2(1 + val / qScale));
end

function metricQ = slnr_metric_q(Ps, noisePower, qBits)
% Divider/LUT model: SLNR is quantized as unsigned Q-format values.
    [K,Nc] = size(Ps);
    metricQ = zeros(K, Nc);
    qScale = 2^qBits;
    noiseQ = max(1, round(noisePower));

    for r = 1:K
        for c = 1:Nc
            signal = max(Ps(r,c), 0);
            leakage = max(sum(Ps(:,c)) - signal, 0);
            metricQ(r,c) = floor(signal * qScale / max(leakage + noiseQ, 1));
        end
    end
end

function [H,info] = umi_sc_channel(B, Nt, fcHz, cfg)
    c0 = 3e8;
    r = sqrt(cfg.dMin^2 + (cfg.dMax^2-cfg.dMin^2)*rand(B,1));
    azUser = (rand(B,1)-0.5) * cfg.sectorDeg*pi/180;
    pos = [r.*cos(azUser), r.*sin(azUser)];
    d2D = sqrt(sum(pos.^2,2));
    H = zeros(B,Nt); isLOS = false(B,1); plDb = zeros(B,1);

    for k = 1:B
        d3D = sqrt(d2D(k)^2 + (cfg.hBS-cfg.hUT)^2);
        isLOS(k) = rand < umi_los_probability(d2D(k));
        plDb(k) = umi_pathloss(d2D(k), d3D, fcHz, cfg.hBS, cfg.hUT, isLOS(k));
        beta = 10^(-plDb(k)/10);
        L = randi([cfg.Lmin cfg.Lmax]);
        Ls = max(L - isLOS(k), 1);
        [tauRms, angStd] = deal(250e-9, 25*pi/180);
        if isLOS(k), tauRms = 80e-9; angStd = 8*pi/180; end
        tau = sort(-tauRms*log(max(rand(1,Ls), realmin)));
        pow = exp(-tau/tauRms).*10.^(0.3*randn(1,Ls));
        pow = pow / max(sum(pow), eps);

        az0 = atan2(pos(k,2), pos(k,1));
        scatterScale = 1;
        if isLOS(k)
            riceK = 10^(9/10); scatterScale = 1/(riceK+1);
            H(k,:) = H(k,:) + sqrt(beta*Nt*riceK/(riceK+1)) * ...
                exp(-1j*2*pi*d3D/(c0/fcHz)) * steering(Nt, sin(az0));
        end
        for l = 1:Ls
            alpha = (randn + 1j*randn)/sqrt(2);
            u = sin(az0 + angStd*randn);
            H(k,:) = H(k,:) + sqrt(beta*Nt*scatterScale*pow(l)) * ...
                alpha * exp(-1j*2*pi*fcHz*tau(l)) * steering(Nt, u);
        end
    end

    
    info = struct('pos',pos, 'd2D',d2D, 'isLOS',isLOS, 'pathLossDb',plDb);
end

function p = umi_los_probability(d)
    d = max(d,1);
    p = min(18/d,1)*(1-exp(-d/36)) + exp(-d/36);
end

function pl = umi_pathloss(d2D, d3D, fcHz, hBS, hUT, isLOS)
    c0 = 3e8; fcGHz = fcHz/1e9; d2D = max(d2D,10); d3D = max(d3D,10);
    dBP = 4*max(hBS-1,0.1)*max(hUT-1,0.1)*fcHz/c0;
    pl1 = 32.4 + 21*log10(d3D) + 20*log10(fcGHz);
    pl2 = 32.4 + 40*log10(d3D) + 20*log10(fcGHz) - 9.5*log10(dBP^2+(hBS-hUT)^2);
    plLos = pl1*(d2D<=dBP) + pl2*(d2D>dBP);
    if isLOS
        pl = plLos + 4*randn;
    else
        plNlos = 35.3*log10(d3D) + 22.4 + 21.3*log10(fcGHz) - 0.3*(hUT-1.5);
        pl = max(plLos, plNlos) + 7.82*randn;
    end
end

function a = steering(Nt, u)
    a = exp(1j*pi*(0:Nt-1)*min(max(u,-0.999),0.999)) / sqrt(Nt);
end

function sr = calc_sr(H, W, noise_W, pStream_W)
    P = abs(H*W).^2; sr = 0;
    for k = 1:size(P,1)
        sig = pStream_W*P(k,k);
        intf = pStream_W*(sum(P(k,:))-P(k,k));
        sr = sr + log2(1 + sig/(intf + noise_W));
    end
end

function X = normalize_columns(X)
    X = X ./ max(sqrt(sum(abs(X).^2,1)), eps);
end

function safe_export_figure(figHandle, fileName, varargin)
    try
        exportgraphics(figHandle, fileName, varargin{:});
    catch ME
        warning('BF_FPGA:ExportSkipped', 'Skipped exporting %s: %s', fileName, ME.message);
    end
end
