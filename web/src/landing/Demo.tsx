/** The product in small: tick a tile and the refund moves. Every balance comes from the engine (see test_overview.py). */
import { useEffect, useRef, useState } from 'react';
import { Mascot } from '../components/Mascot';
import { ChoiceGroup, Thing } from '../ui';
import { Amount, toCents } from './Amount';
import demo from './demo.json';
import { useMotion } from './motion';
import { l } from './texts';

const { topics } = demo;
const balances = demo.balances as Record<string, string>;
const FIRST = ['commute', 'craftsmen'];

/** The refund in cents for the ticked topics. */
export const refund = (chosen: string[]) => Math.abs(toCents(balances[topics.map((topic) => (chosen.includes(topic) ? '1' : '0')).join('')] as string));

export function Demo() {
  const motion = useMotion();
  const [chosen, setChosen] = useState(FIRST);
  const touched = useRef(false);
  // Two tiles tick themselves once, so that everybody sees what the page is about. The first tap of a visitor stops it.
  useEffect(() => {
    if (!motion || touched.current) return;
    setChosen([]);
    const timers = FIRST.map((_, i) => setTimeout(() => !touched.current && setChosen(FIRST.slice(0, i + 1)), 1100 + i * 800));
    return () => timers.forEach(clearTimeout);
  }, [motion]);
  const toggle = (topic: string) => {
    touched.current = true;
    setChosen((now) => (now.includes(topic) ? now.filter((t) => t !== topic) : [...now, topic]));
  };
  return (
    <section className="lp-demo" aria-labelledby="demo">
      <div className="lp-app">
        <div className="lp-app-head" data-tab="about">
          <p aria-hidden="true">
            {l.demo.area}
            <Mascot size={28} />
          </p>
          <div className="lp-app-steps" aria-hidden="true">
            {topics.map((topic, i) => (
              <i key={topic} data-on={i < chosen.length || undefined} />
            ))}
          </div>
          <h2 id="demo">{l.demo.title}</h2>
        </div>
        <ChoiceGroup<string>
          variant="tiles"
          label={l.demo.title}
          options={topics.map((topic) => {
            const text = l.demo.topics[topic] as NonNullable<(typeof l.demo.topics)[string]>;
            return { value: topic, label: text.label, hint: text.hint, icon: <span className="lp-tab" data-tab={text.tab}><Thing name={text.thing} /></span> };
          })}
          selected={chosen}
          onToggle={toggle}
        />
      </div>
      <div className="sheet" role="status">
        <p className="lp-demo-label">{l.demo.result}</p>
        <p className="lp-demo-amount">
          <Amount cents={refund(chosen)} />
        </p>
      </div>
      <p className="lp-demo-note">{l.demo.note}</p>
    </section>
  );
}
