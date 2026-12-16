import {makeProject} from '@revideo/core';
import scene from './scene';

export default makeProject({
  scenes: [scene],
  variables: {plan: {scenes: [], theme: 'violet', aspect: '9:16'}},
});
