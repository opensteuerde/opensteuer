// `/ueber`: what this program is, where its source lies (section 13 of the AGPL asks for that) and whose work is inside.

import { useEffect, useState } from 'react';
import { buttonClass, Icon, Points } from '../ui';
import { a } from './texts';
import './about.css';

/** The licences of the packages in the page, written by the build (vite.config.ts). */
async function licences(): Promise<string> {
  const answer = await fetch('/licences.txt');
  const text = await answer.text();
  // A host that knows no such file answers with the page itself.
  if (!answer.ok || /^\s*<!doctype/i.test(text)) throw new Error('no licences');
  return text;
}

export function AboutPage({ project = __PROJECT__ }: { project?: typeof __PROJECT__ }) {
  const [text, setText] = useState<string>();
  useEffect(() => {
    document.title = `${a.title} | opensteuer`;
  }, []);
  const load = () => {
    if (text === undefined) licences().then(setText, () => setText(a.failed));
  };
  return (
    <div className="about">
      <header>
        <h1 className="question">{a.title}</h1>
        <p className="db-lead">{a.lead}</p>
        <p className="about-version">{a.version(project.version)}</p>
      </header>
      <Points items={a.points} />
      {project.source && (
        <a className={buttonClass('secondary', 'about-source')} href={project.source} target="_blank" rel="noreferrer">
          {a.source}
        </a>
      )}
      <section aria-labelledby="licence">
        <h2 id="licence">{a.licence}</h2>
        <p>{a.licenceText}</p>
      </section>
      <section aria-labelledby="others">
        <h2 id="others">{a.others}</h2>
        <p>{a.othersText}</p>
        <details className="card about-licences" onToggle={load}>
          <summary>
            {a.show}
            <Icon name="chevron" size={20} />
          </summary>
          <pre tabIndex={0}>{text ?? a.loading}</pre>
        </details>
      </section>
    </div>
  );
}
