import { ACTIONS, TOPICS, type Glyph } from './icons';

/** One icon per section of the flow. */
const GROUPS: Record<string, Glyph | undefined> = {
  about: TOPICS.person,
  children: TOPICS.child,
  job: TOPICS.briefcase,
  family: TOPICS.child,
  home: TOPICS.home,
  health: TOPICS.heart,
  provision: TOPICS.piggy,
  money: TOPICS.coins,
  capital: TOPICS.chart,
  rental: TOPICS.key,
  farm: TOPICS.leaf,
  business: TOPICS.shop,
  special: TOPICS.blocks,
  abroad: TOPICS.globe,
};

export type IconName = keyof typeof ACTIONS;

/** Small pictures need a thicker line on the grid to look as strong as the words beside them. */
const WEIGHT = { 16: 2.1, 20: 1.9, 22: 1.8 };

export function Drawing({ glyph: [line, solid], size, className }: { glyph: Glyph; size: 16 | 20 | 22; className?: string }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0.6 0.6 18.8 18.8" fill="none" stroke="currentColor" strokeWidth={WEIGHT[size]} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {line && <path d={line} />}
      {solid && <path d={solid} fill="currentColor" stroke="none" />}
    </svg>
  );
}

/** One set, 16 or 20 px. Decorative: the text beside it carries the meaning. */
export function Icon({ name, size = 16 }: { name: IconName; size?: 16 | 20 }) {
  return <Drawing className="ui-icon" glyph={ACTIONS[name]} size={size} />;
}

/** The round picture of a topic or a section. */
export function TopicIcon({ topic, group }: { topic?: string | null; group?: string }) {
  return (
    <span className="ui-choice-icon" aria-hidden="true">
      <Drawing glyph={(topic ? TOPICS[topic] : undefined) ?? GROUPS[group ?? ''] ?? ACTIONS.circle} size={22} />
    </span>
  );
}
