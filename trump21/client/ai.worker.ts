import { choose } from '../shared/brt.ts'
self.onmessage = ({ data }) => self.postMessage(choose(data))
