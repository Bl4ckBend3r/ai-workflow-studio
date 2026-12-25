"""Local FFmpeg scene fallback. Input text is read from data files."""
import textwrap

from backend import reel_quality
from backend.processes import run_command


def render(scene, folder, ffmpeg, size, fps, preset, subtitles, *, foreground=False):
    width, height = size
    duration = scene["duration"]
    args = [ffmpeg,"-v","error","-y","-filter_complex_threads","1","-f","lavfi","-i",
            f"color=c=0x{preset.colors[0][1:]}:s={width}x{height}:r={fps}:d={duration}"]
    filters, previous = [], "0:v"
    media = [layer for layer in scene["layers"] if layer["role"] in {"image","video"}]
    if foreground and scene["visual"]["blender"]["template"]=="product":
        product = next((layer for layer in media if layer["role"]=="image" and not layer.get("graphic")),None)
        if product:
            media.remove(product)
    for i, layer in enumerate(media, 1):
        image = layer["role"] == "image"
        args += ["-protocol_whitelist","file"]
        if image:
            args += ["-loop","1","-framerate",str(fps),"-t",str(layer["end"]-layer["start"])]
        args += ["-i",layer["file"]]
        start, end = layer["start"], layer["end"]
        fit = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,format=rgba,"
               f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black@0" if layer.get("graphic") else
               f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}")
        if scene.get("direction") and not layer.get("graphic"):
            first,last = scene["direction"]["keys"]
            scale = first["scale"]
            w,h = [2*round(v*scale/2) for v in size]
            def position(axis,dim):
                start = first[axis]*dim/100
                delta = (last[axis]-first[axis])*dim/100
                center = "iw-ow" if axis=="x" else "ih-oh"
                return f"({center})/2-({start})-({delta})*n/{max(1,scene['frames']-1)}"
            fit = (f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                   f"crop={width}:{height}:x='{position('x',width)}':y='{position('y',height)}'")
            grade = {"natural":"eq=contrast=1.04:saturation=1.05","warm":"colorbalance=rs=.045:bs=-.04",
                     "cool":"colorbalance=rs=-.03:bs=.04","noir":"hue=s=0,eq=contrast=1.22"}
            fit += ","+grade[scene["direction"]["profile"]]
        if not image and scene.get("productionMode") in {"documentary","generative"}:
            fit += f",tpad=stop_mode=clone:stop_duration={duration}"
            end = duration
        x,y = "0","0"
        if layer.get("graphic") and scene.get("direction"):
            direction = scene["direction"]
            q = f"({direction['phase']}+t*{direction['span']}/{duration})"
            action = direction["action"]
            if action!="none":
                x = f"W*.32*({q}-.5)"
                y = f"H*.08*cos(2*PI*{q})"
                if action=="orbit":
                    x = f"W*.24*sin(2*PI*{q})"
                if action in ("rise","fall"):
                    y = f"H*{'-' if action=='rise' else ''}.85*({q}-.5)"
        filters += [
            f"[{i}:v]{fit},setsar=1,setpts=PTS-STARTPTS+{start}/TB[media{i}]",
            f"[{previous}][media{i}]overlay=x='{x}':y='{y}':eof_action=pass:repeatlast=0:"
            f"enable='gte(t,{start})*lt(t,{end})'[base{i}]",
        ]
        previous = f"base{i}"
    titles = [(layer, False) for layer in scene["layers"] if layer["role"] == "text"]
    if foreground:
        args += ["-framerate",str(fps),"-start_number","1","-i","frame-%04d.png"]
        filters.append(f"[{previous}][{len(media)+1}:v]overlay=shortest=1[blender]")
        previous = "blender"
        titles = []
    titles += [(cue, True) for cue in scene["captions"]]
    caption_px, caption_pos, _, caption_fit = reel_quality.caption_metrics(scene,(width,height),subtitles)
    for i, (layer, caption) in enumerate(titles):
        size = caption_px if caption and caption_fit else max(10,caption_px if caption else round(min(width,height)*.065))
        color = subtitles.color if caption else preset.colors[2]
        safe = scene.get("visual", {}).get("safeZones", False) and height > width
        top, bottom = (.12,.22) if safe or caption_fit else (.07,.10)
        positions = {"bottom":f"h-th-h*{bottom}", "center":"(h-th)/2", "top":f"h*{top}"}
        y = positions[caption_pos] if caption else "h*.65-th/2"
        filename = f"label-{i}.txt"
        line_width = max(8,int(width*.79/(size*.65)))
        wrapped = "\n".join(textwrap.fill(line, width=line_width) for line in layer["text"].splitlines())
        (folder/filename).write_text(wrapped, encoding="utf-8")
        filters.append(f"[{previous}]drawtext=textfile={filename}:expansion=none:fontsize={size}:"
                       f"fontcolor=0x{color[1:]}:borderw={max(1,size//12)}:bordercolor=black:"
                       f"x=(w-tw)/2:y={y}:enable='gte(t,{layer['start']})*lt(t,{layer['end']})'[text{i}]")
        previous = f"text{i}"
    if filters:
        args += ["-filter_complex",";".join(filters)]
    args += ["-map",f"[{previous}]" if filters else previous,"-an","-frames:v",str(scene["frames"]),
             "-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-movflags","+faststart","scene.mp4"]
    run_command(args, folder, timeout=420)
