import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {Edit, Props} from './Edit';
const empty: Props = {job: '', frames: 30, scenes: []};
registerRoot(() => <Composition id="Edit" component={Edit} durationInFrames={30} fps={30} width={1080} height={1920} defaultProps={empty} calculateMetadata={({props}) => ({durationInFrames: props.frames})} />);
