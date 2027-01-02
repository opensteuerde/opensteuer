// The parts of an answer that was worked out or checked by hand: the sum, what to do, and the law folded below.

import { Icon } from '../../ui';
import { b } from './texts';
import type { LawView, Topic, TopicsBlock } from './types';

export function Topics({ block }: { block: TopicsBlock }) {
  return (
    <>
      {block.topics.map((topic) => (
        <Part key={topic.title} topic={topic} />
      ))}
      {block.missing && (
        <section className="block-missing">
          <h4>{b.topics.missing}</h4>
          <p>{block.missing}</p>
        </section>
      )}
    </>
  );
}

function Part({ topic }: { topic: Topic }) {
  const { rows, total, steps } = topic;
  const Steps = steps?.ordered ? 'ol' : 'ul';
  return (
    <section className="answer-block block-topic">
      <h3>{steps && !topic.text ? steps.title : topic.title}</h3>
      {topic.text && <p>{topic.text}</p>}
      {rows.length > 0 && (
        <dl className="block-sum">
          {rows.map((row) => (
            <div key={row.label}>
              <dt>
                {row.label}
                {row.how && <span>{row.how}</span>}
              </dt>
              <dd>{row.amount}</dd>
            </div>
          ))}
          {total && (
            <div className="block-total">
              <dt>
                {total.label}
                {total.how && <span>{total.how}</span>}
              </dt>
              <dd>{total.amount}</dd>
            </div>
          )}
        </dl>
      )}
      {steps && (
        <Steps>
          {steps.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </Steps>
      )}
      {topic.form && (
        <p className="block-form">
          {b.topics.form} <strong>{topic.form}</strong>
        </p>
      )}
      {topic.law.length > 0 && <Law law={topic.law} />}
    </section>
  );
}

function Law({ law }: { law: LawView[] }) {
  return (
    <details className="block-more">
      <summary>
        <span>
          {b.topics.law}
          <span className="block-cited">{law.map((item) => item.citation).join(', ')}</span>
        </span>
        <Icon name="chevron" />
      </summary>
      <ul>
        {law.map((item) => (
          <li key={item.citation}>
            <strong>{item.citation}</strong>
            {item.title && <span>{item.title}</span>}
            {item.text && <blockquote>{item.text}</blockquote>}
            {item.note && <p>{item.note}</p>}
            {item.url && (
              <a href={item.url} target="_blank" rel="noreferrer">
                {b.topics.read}
              </a>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}
