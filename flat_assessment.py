"""Conservative, deterministic raster appearance assessment; never changes model input.

Edges, not whole-image gradients, are excluded from the solid-colour test.
No network or provider calls. An ambiguous classification does not authorize a
direct path; the existing image-design route remains available.
"""
import cv2
import numpy as np
from PIL import Image
from image_input import decode_image

VERSION = "flat-v1"

def assess_flat(payload):
    if not isinstance(payload, dict) or set(payload) != {"image"}:
        raise ValueError("平面判断只接受原始图片。")
    original = decode_image(payload["image"])
    width, height = original.size
    im = original.copy()
    # A bounded analysis copy only. Recognition receives the original bytes.
    im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    a = np.asarray(im)
    alpha = a[:,:,3]
    visible = alpha >= 245
    total = int(np.count_nonzero(alpha >= 16))
    result = {"assessment_version": VERSION, "input_resolution": [width,height],
              "analysis_resolution": list(im.size), "uses_paid_api": False}
    def done(status, reasons, metrics=None):
        return {**result, "classification": status, "reasons": reasons, "metrics": metrics or {}}
    if total < 100 or min(im.size) < 32 or np.count_nonzero(visible) < 100:
        return done("uncertain", ["有效图形过小或透明度过低，无法可靠判断。"])
    # Preserve the actual opaque RGB; partially transparent pixels are excluded
    # from the colour comparison but broad transparency is treated as ambiguous.
    rgb = a[:,:,:3].copy()
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    kernel = np.ones((3,3), np.uint8)
    hard = np.zeros(visible.shape, bool)
    for axis in (0,1):
        d = np.linalg.norm(np.diff(lab,axis=axis),axis=2) > 21
        if axis == 0:
            hard[:-1,:] |= d; hard[1:,:] |= d
        else:
            hard[:,:-1] |= d; hard[:,1:] |= d
    hard |= ~visible
    edge = cv2.dilate(hard.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
    core = visible & ~edge
    # Select a uniform border background only for the analysis; no pixels are removed.
    border = np.concatenate((lab[0],lab[-1],lab[:,0],lab[:,-1]))
    border_alpha = np.concatenate((alpha[0],alpha[-1],alpha[:,0],alpha[:,-1]))
    background = np.zeros(visible.shape,bool)
    if np.mean(border_alpha >= 245) > .9:
        b = np.median(border,axis=0)
        if np.mean(np.linalg.norm(border-b,axis=1)<12) > .88:
            background = np.linalg.norm(lab-b,axis=2)<12
    foreground = visible & ~background
    fg_core = core & foreground
    fg_count = int(foreground.sum())
    core_count = int(fg_core.sum())
    if fg_count < 80 or core_count < max(40, .18*fg_count):
        return done("uncertain",["主体或细笔画太小，平面性判断置信不足。"],
                    {"foreground_pixels":fg_count,"interior_pixels":core_count})
    # Greedy palette from interior colour modes; only small within-mode deviations
    # are allowed. The palette is restricted for this production workflow.
    sample = lab[fg_core]
    if len(sample)>120000:
        sample=sample[np.linspace(0,len(sample)-1,120000,dtype=np.int64)]
    bins = np.minimum((sample/8).astype(np.int32),31)
    codes = bins[:,0]*1024+bins[:,1]*32+bins[:,2]
    histogram = np.bincount(codes,minlength=32768)
    remaining = np.ones(len(sample),bool)
    palette=[]
    for _ in range(6):
        if remaining.sum() < max(20,.008*len(sample)):
            break
        counts=np.bincount(codes[remaining],minlength=32768)
        code=counts.argmax()
        if counts[code] < max(10,.012*len(sample)): break
        center=np.median(sample[remaining & (codes==code)],axis=0)
        palette.append(center)
        remaining &= np.linalg.norm(sample-center,axis=1)>12
    unmatched=float(remaining.mean())
    # Detect continuous interior variation at a broader scale. Hard boundaries
    # must not be mistaken for gradients; require the whole sample window to be core.
    broad = cv2.erode(core.astype(np.uint8),np.ones((9,9),np.uint8)).astype(bool) & foreground
    lab_max=cv2.dilate(lab,np.ones((9,9),np.uint8))
    lab_min=cv2.erode(lab,np.ones((9,9),np.uint8))
    variation=np.linalg.norm(lab_max-lab_min,axis=2)
    varied=float(np.mean(variation[broad]>13)) if broad.any() else 0.0
    soft=float(np.count_nonzero((alpha>=16)&(alpha<245))/max(total,1))
    metrics={"solid_palette_modes":len(palette),"unmatched_interior_ratio":round(unmatched,4),
             "continuous_variation_ratio":round(varied,4),"partial_alpha_ratio":round(soft,4),
             "interior_coverage":round(core_count/max(fg_count,1),4)}
    if soft>.10 or unmatched>.075 or varied>.10:
        return done("ai_recommended",["发现连续色调变化、纹理或半透明区域，建议 AI 平面化。"],metrics)
    if unmatched>.025 or varied>.035 or soft>.035 or not palette:
        return done("uncertain",["存在难以确认的颜色变化，请使用 AI 平面化。"],metrics)
    return done("flat",["主体由稳定纯色色块组成，未发现显著连续光影。可保留原图直接建模。"],metrics)
