"""Use the 09 character matte and arm joints to guide sleeves before inpainting."""
import numpy as np
from scipy import ndimage as ndi

from .design import LENGTH, SKIP, DESIGN, KEEP, TINT, lengths, rgb, sleeve_color

LUMA = np.array([.299, .587, .114], np.float32)


def ramp(v):
    return np.clip(v, 0., 1.)


def colorize(pixels, area, color, smooth=False):
    if color is None or not np.any(area > .45):
        return
    patch = ndi.find_objects((area > .002).astype(np.uint8))[0]
    src = pixels[patch]
    alpha = area[patch][..., None]
    light = src @ LUMA
    if smooth:
        # Remove cable-knit ridges without sampling the page or nearby clothes.
        support = alpha[..., 0]
        light = ndi.gaussian_filter(light * support, 13.) / np.maximum(.02, ndi.gaussian_filter(support, 13.))
    center = max(.05, np.median(light[area[patch] > .45]))
    shade = (light / center) ** (.60 if smooth else .85)
    target = np.asarray(color, np.float32) * shade[..., None]
    shine = ramp((light - center) / max(1.-center,.05)) ** 1.6
    target += (1. - target) * shine[..., None] * (.22 if smooth else .60)
    src += (ramp(target) - src) * alpha


def limb(arm, cuff, person, scale):
    a, b, c = arm
    if min(b[2], c[2]) < .45 or np.linalg.norm(b[:2]-c[:2]) < 18:
        return None
    width = cuff[2] if cuff else scale * .155
    width = np.clip(width, .09 * scale, .25 * scale)
    h, w = person.shape
    points = np.asarray(arm[:, :2], dtype=np.float32)
    x0, y0 = np.maximum(np.floor(points.min(0)-1.4*width), 0).astype(int)
    x1, y1 = np.minimum(np.ceil(points.max(0)+1.4*width), (w,h)).astype(int)
    if x1 <= x0 or y1 <= y0:
        return None
    patch = np.s_[y0:y1, x0:x1]
    yy, xx = np.ogrid[y0:y1, x0:x1]
    xx, yy = xx.astype(np.float32), yy.astype(np.float32)
    depth = np.full((y1-y0,x1-x0), 3., np.float32)
    reach = np.zeros_like(depth)
    radii = (1.04, 1.08, .80)
    for i in (0,1):
        if i == 0 and a[2] < .43:
            continue
        px, py = points[i]
        dx, dy = points[i+1] - points[i]
        d = max(1., float(dx*dx+dy*dy))
        t = ((xx-px)*dx + (yy-py)*dy) / d
        along = np.clip(t, 0., 1.)
        radius = width * (radii[i] + (radii[i+1]-radii[i])*along)
        dist = np.hypot(xx-px-dx*along, yy-py-dy*along)/radius
        update = dist < depth
        reach[update] = i + along[update]
        depth[update] = dist[update]
    weight = ramp((1.06-depth)/.24) * person[patch]
    if cuff is not None:
        rect, alpha = cuff[3], cuff[5]
        edge = np.zeros_like(person)
        edge[rect] = alpha
        weight = np.maximum(weight, edge[patch])
    return patch, weight, reach


def garment_zones(raw, hair, person, joints, cuffs, evidence, options, mode):
    h,w = person.shape
    if min(joints[5:7,2]) < .36:
        return None
    shoulders = joints[5:7,:2].mean(0)
    hip = joints[11:13,:2].mean(0)
    span = float(np.linalg.norm(joints[5,:2]-joints[6,:2]))
    scale = float(np.linalg.norm(hip-shoulders))
    if max(joints[11:13,2]) < .30 or scale < .5*span:
        scale = max(span*1.32, .27*h)
        hip = shoulders + [0.,scale]
    scale = max(24., scale)
    y, x = np.ogrid[:h,:w]
    y = y.astype(np.float32)
    x = x.astype(np.float32)
    level = (y - float(shoulders[1]))/scale
    center = float(shoulders[0]) + ramp(level) * float(hip[0]-shoulders[0])
    side = np.abs(x-center) / max(.33*scale, .5*span)
    # Exclude the face and locks already guided by the hair color controls.
    if joints[0,2] > .4:
        nx, ny = joints[0,:2]
        face = ramp((1.04 - np.hypot((x-nx)/(.37*scale), (y-ny)/(.19*scale)))/.09)
        hair = np.maximum(hair, face)
    body = person * ramp((level+.12)/.095) * ramp((1.64-side)/.38) * (1.-hair)
    whole = np.zeros_like(person)
    covered = np.zeros_like(person)
    exposed = np.zeros_like(person)
    changes = []
    desired = lengths(options)
    for index, cuff in enumerate(cuffs):
        pos = joints[[5+index,7+index,9+index]]
        region = limb(pos, cuff, person, scale)
        if not region:
            continue
        rect, field, position = region
        field *= 1-hair[rect]
        current, _, hand = evidence[index]
        ask = desired[index] if mode == DESIGN else SKIP
        previous = LENGTH[current] if current else None
        length = previous if ask == SKIP else LENGTH[ask]
        whole[rect] = np.maximum(whole[rect], field)
        if length is None:
            continue
        weight = ramp((length-position+.03)/.06) if 0. < length < 2. else float(length == 2.)
        covered[rect] = np.maximum(covered[rect], field * weight)
        if previous is not None and length < previous and hand is not None:
            # Replace the *old fabric* in the guide only, never the original hands.
            if .18 < (hand @ LUMA) < .995:
                area = field * (1-weight)
                if previous < 2:
                    area *= ramp((previous - position + .055)/.07)
                exposed[rect] = np.maximum(exposed[rect], area)
                changes.append((rect, area, hand, pos, cuff[2] if cuff else .155*scale))
    torso = body * (1.-whole)
    lower = torso * ramp((level-1.04)/.16)
    upper = torso - lower
    # Separate a visible, light underlayer from the outer garment.
    lum = raw @ LUMA
    sleeve_lights = lum[covered > .65]
    threshold = (float(np.median(sleeve_lights)) + .09) if sleeve_lights.size else .7
    inner = upper * ramp((.83-side)/.32) * ramp((lum-threshold+.04)/.085)
    return upper, inner, lower, covered, exposed, whole, changes


def prepare(raw, base, person, repaint, joints, cuffs, evidence, options, mode, hair):
    zones = garment_zones(raw, hair, person, joints, cuffs, evidence, options, mode)
    if zones is None:
        return base, repaint, None, "肩部不可见，未做局部引导"
    upper, inner, lower, covered, exposed, whole, changes = zones
    preserve = mode in (KEEP, TINT)
    result = base.copy()
    targets = []
    if mode != KEEP:
        targets = [(upper-inner, options["color"]), (inner, options["inner_color"]),
                   (covered, sleeve_color(options)), (lower, options["bottom_color"])]
        for field, name in targets:
            colorize(result, field, rgb(name))
        for rect, area, skin, arm, width in changes:
            colorize(result[rect], area, skin, smooth=True)
            forearm_layer(result, rect, area, skin, arm, width)
    if preserve:
        protect = ramp(upper + lower + whole)
        # Keep the illuminated edge of the original cuffs and knit textures.
        locked = repaint * (1.-protect)
        return result, locked, (protect, result, [], True), "原衣区域保留纹理" if mode == TINT else "保护原图服装区域"
    # Preserve the old arm position when changing sleeve length. In a writing
    # pose the sampler otherwise continues the bright page across the wrist.
    weight = np.maximum(repaint, exposed) * (1. - .34*exposed)
    color_mask = np.zeros_like(person)
    for area, name in targets:
        if name != SKIP:
            np.maximum(color_mask, area, out=color_mask)
    # Weak final tint keeps generated folds while stabilizing the chosen hue.
    tint = .21*color_mask * (1.-exposed)
    detail = "已按左右袖长建立重绘范围" if changes else "服装位置与配色已用于换人底图"
    return result, weight, (tint, result, changes, False) if tint.any() or changes else None, detail


def forearm_layer(image, rect, area, hand, arm, width):
    """Extend wrist tones along previously covered forearms, keeping generated shading."""
    elbow, wrist = arm[1, :2], arm[2, :2]
    vector = elbow - wrist
    length = np.linalg.norm(vector)
    if length < 18:
        return
    y, x = np.ogrid[rect[0], rect[1]]
    dx, dy = vector / length
    x, y = x.astype(np.float32)-wrist[0], y.astype(np.float32)-wrist[1]
    along = (dx*x + dy*y) / length
    # The detected wrist can be a few pixels inside the old ribbed cuff.
    edge = max(1, round(.095*width))
    cross = (y*dx - x*dy) * (1. if dx >= 0. else -1.) / max(1.,width)
    extension = ndi.maximum_filter(area, size=2*edge+1)
    extension *= ramp((.48-np.abs(cross-.065))/.12) * ramp((.08-along)/.10)
    blend = ndi.gaussian_filter(np.maximum(area,extension), .75)
    blend *= ramp((.98-along)/.18)
    if not np.any(blend > .3):
        return
    region = image[rect]
    # Carry the original silhouette shadow onto the new forearm.
    shadow = ndi.gaussian_filter(area, max(1.,width*.095))
    cast = np.clip(.997 - .095*ramp(along) - .16*cross, .70, 1.105)
    cast *= 1. - .22*ramp((.96-shadow)/.52) * ramp((cross+.08)/.18) * ramp((along+.074)/.12)
    tone = hand * cast[..., None]
    # Keep low-frequency light variation. Suppress the false paper/cloth edge.
    light = region @ LUMA
    diff = np.clip(light - tone @ LUMA, -.10, .10)
    shade = ndi.gaussian_filter(diff*blend, max(2.,width*.12))
    tone = ramp(tone + shade[..., None] * .29)
    distance = np.linalg.norm(region-tone,axis=-1)
    # Repair a strip only when the sampler has continued paper through the arm.
    core = (blend > .94) & (along > .08) & (along < .7)
    warmth = max(.06, float(hand[0]-hand[1]))
    off_tone = ((region[...,0]-region[...,1]) < .58*warmth) | (region[...,0] < .76*hand[0])
    if core.any() and off_tone[core].mean() > .18:
        confidence = .14 + .86*ramp((distance-.035)/.08)
        region += (tone - region) * (blend*confidence)[...,None]
    # Blend the old wrist line from the hand side into the exposed arm.
    width_mask = ramp((.5-np.abs(cross-.08))/.11)
    band = width_mask * ramp((.11-along)/.09) * ramp((along+.16)/.045)
    band *= ndi.maximum_filter(area, size=2*round(.27*width)+1)
    valid = (np.linalg.norm(region-tone,axis=-1) < .18) & (width_mask > .5)
    sigma = max(1., width*.18)
    den = ndi.gaussian_filter(valid.astype(np.float32), sigma)
    low = ndi.gaussian_filter(region*valid[...,None], (sigma,sigma,0))
    low = np.where(den[...,None] > .04, low / np.maximum(.04,den[...,None]),tone)
    region += (low-region)*band[...,None]


def finish_layer(image, layer):
    area, guide, sleeves, keep = layer
    if keep:
        image += (guide-image) * area[...,None]
    else:
        # Transfer tint only. Reusing the guide's luminance would bring back buttons.
        if area.any():
            ratio = (image @ LUMA) / np.maximum(guide @ LUMA, .05)
            colored = ramp(guide * ratio[...,None])
            image += (colored-image) * area[...,None]
        for change in sleeves:
            forearm_layer(image, *change)
