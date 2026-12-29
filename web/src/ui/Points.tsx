import { Icon, type IconName } from './Icon';

/** What would be a paragraph, said in a few short lines, each with a sign one recognises. */
export function Points({ items, large = false }: { items: ReadonlyArray<readonly [icon: IconName, text: string]>; large?: boolean }) {
  return (
    <ul className={`ui-points${large ? ' ui-points--large' : ''}`}>
      {items.map(([icon, text]) => (
        <li key={text}>
          <Icon name={icon} size={large ? 20 : 16} />
          <span>{text}</span>
        </li>
      ))}
    </ul>
  );
}
