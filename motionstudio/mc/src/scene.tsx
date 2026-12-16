/** Motion Canvas 2D-API scene (generator timeline, signals, tweens) driven by the Motion Studio plan. */
import {makeScene2D, Rect, Txt, Circle, Layout, Node} from '@revideo/2d';
import {all, createRef, easeOutBack, easeOutCubic, easeInCubic, map, sequence, tween, useScene, waitFor} from '@revideo/core';

const THEMES: Record<string, string[]> = {
  violet: ['#090814', '#8b5cf6', '#3cf2a6'], ocean: ['#040c1a', '#1e90ff', '#00e5ff'], ember: ['#120706', '#ff5e3a', '#ffcc40'],
  forest: ['#040f0b', '#22c55e', '#bef264'], rose: ['#100610', '#ec4899', '#ffd60a'],
};
const FONT = 'system-ui, -apple-system, Segoe UI, Roboto, DejaVu Sans, sans-serif';

export default makeScene2D('plan', function* (view) {
  const plan: any = useScene().variables.get('plan', {scenes: []})();
  const [bg, c1, c2] = THEMES[plan.theme] || THEMES.violet;
  const portrait = plan.aspect === '9:16';
  const W = plan.aspect === '16:9' ? 1920 : 1080;
  view.fill(bg);
  const orbs = [0, 1, 2].map((i) => <Circle size={500 + i * 160} fill={i % 2 ? c2 : c1} opacity={0.12} x={(i - 1) * 300} y={-400 + i * 300} />) as Circle[];
  orbs.forEach((o) => view.add(o));

  for (const s of plan.scenes) {
    const dur = Math.max(1.2, s.duration || 3);
    const box = createRef<Layout>();
    const head = createRef<Txt>();
    const numTxt = createRef<Txt>();
    const reveal: Node[] = [];
    const kids: any[] = [];
    if (s.type === 'stat') {
      kids.push(<Txt ref={numTxt} text={'0' + (s.unit || '')} fill={c2} fontFamily={FONT} fontWeight={900}
        fontSize={Math.min(portrait ? 150 : 170, Math.floor((W * 1.6) / Math.max(4, (Math.round(Number(s.value) || 0).toLocaleString('en-US') + (s.unit || '')).length)))} />);
    }
    kids.push(<Txt ref={head} text={s.type === 'quote' ? `“${s.quote || s.heading || ''}”` : s.heading || ''} fill={'#f6f6fa'} fontFamily={FONT}
                   fontWeight={800} fontSize={s.type === 'quote' ? 64 : portrait ? 96 : 88} textWrap={true} textAlign={'center'} width={W - 160} />);
    if (s.body || s.author) kids.push(<Txt text={s.type === 'quote' ? `— ${s.author || ''}` : s.body} fill={'#b2b6c8'} fontFamily={FONT} fontSize={46} />);
    (s.type === 'bullets' || s.type === 'diagram' ? s.items || [] : []).forEach((it: string, i: number) => {
      const r = (<Rect layout padding={[22, 34]} radius={24} fill={'#ffffff12'} stroke={i % 2 ? c2 : c1} lineWidth={4} opacity={0}>
        <Txt text={`${s.type === 'bullets' ? i + 1 + '.  ' : ''}${it}`} fill={'#ffffff'} fontFamily={FONT} fontWeight={700} fontSize={50} />
      </Rect>) as Rect;
      reveal.push(r); kids.push(r);
    });
    if (s.type === 'chart' && s.data?.length) {
      const mx = Math.max(...s.data.map((d: any) => d.value), 1);
      const bars = s.data.map((d: any, i: number) => (
        <Layout layout direction={'column'} alignItems={'center'} gap={10}>
          <Txt text={Number(d.value).toLocaleString('en-US')} fill={'#fff'} fontFamily={FONT} fontWeight={800} fontSize={38} />
          <Rect width={120} height={Math.max(8, (portrait ? 700 : 500) * d.value / mx)} radius={[18, 18, 0, 0]} fill={i % 2 ? c2 : c1} />
          <Txt text={String(d.label).slice(0, 10)} fill={'#b2b6c8'} fontFamily={FONT} fontSize={32} />
        </Layout>)) as Layout[];
      bars.forEach((b) => b.opacity(0));
      reveal.push(...bars);
      kids.push(<Layout layout direction={'row'} alignItems={'end'} gap={40}>{bars}</Layout>);
    }
    view.add(<Layout ref={box} layout direction={'column'} gap={36} alignItems={'center'} width={W - 160} y={portrait ? -150 : 0} opacity={0}>{kids}</Layout>);

    let used = 0.6;
    yield* all(box().opacity(1, 0.35), head().scale(0.6, 0).to(1, 0.6, easeOutBack));
    if (reveal.length) {
      yield* sequence(0.18, ...reveal.map((r) => all(r.opacity(1, 0.4), r.scale(0.85, 0).to(1, 0.45, easeOutCubic))));
      used += 0.18 * (reveal.length - 1) + 0.45;
    }
    if (s.type === 'stat') {
      const t = Math.min(1.4, dur * 0.4);
      const v = Number(s.value) || 0;
      yield* tween(t, (x) => numTxt().text(Math.round(map(0, v, easeOutCubic(x))).toLocaleString('en-US') + (s.unit || '')));
      used += t;
    }
    yield* waitFor(Math.max(0, dur - used - 0.3));
    yield* box().opacity(0, 0.3, easeInCubic);
    box().remove();
  }
});
