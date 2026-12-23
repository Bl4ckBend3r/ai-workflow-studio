import React, {useLayoutEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {Composition, Img, OffthreadVideo, Sequence, registerRoot, staticFile, useCurrentFrame} from 'remotion';
import {data, initialize} from './scene-data';

const view = {__html: data.markup};
const mediaStyle = {width: '100%', height: '100%', objectFit: 'cover'};

function Media({layer}) {
  const src = staticFile(layer.file);
  if (layer.role === 'image') return <Img src={src} style={layer.graphic ? {...mediaStyle, objectFit:'contain'} : mediaStyle}/>;
  const from = Math.ceil(layer.start * data.fps - 1e-8);
  const end = Math.ceil(layer.end * data.fps - 1e-8);
  if (end <= from) return null;
  return <Sequence from={from} durationInFrames={end-from} layout="none">
    <OffthreadVideo src={src} muted style={mediaStyle}/>
  </Sequence>;
}

function Scene() {
  const frame = useCurrentFrame();
  const clock = useRef(null);
  const surface = useRef(null);
  const [targets, setTargets] = useState([]);
  useLayoutEffect(() => {
    clock.current = initialize();
    setTargets(data.layers.map(layer => surface.current.querySelector('#'+layer.id)));
  }, []);
  useLayoutEffect(() => { clock.current(frame / data.fps); }, [frame]);
  return <>
    <style>{data.css}</style>
    <div ref={surface} dangerouslySetInnerHTML={view}/>
    {targets.map((target, i) => createPortal(<Media layer={data.layers[i]}/>,target,data.layers[i].id))}
  </>;
}

registerRoot(() => <Composition id="StudioScene" component={Scene} fps={data.fps}
  durationInFrames={data.frames} width={data.width} height={data.height}/>);
