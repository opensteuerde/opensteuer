import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../api';
import { formatMoney } from '../money';
import type { Case } from '../plan';
import { Button, ChoiceGroup, Icon } from '../ui';
import { BOTH, type PrintedLine, type ReadCertificate } from './api';
import { bt } from './texts';

type Existing = 'add' | 'replace';

interface Props {
  found: ReadCertificate;
  case: Case;
  onAccept: (owner: string, existing: Existing | null) => Promise<void>;
  onClose: () => void;
}

/** Everything that was found on one certificate, to be compared with the paper. */
export function Proposal({ found, case: c, onAccept, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const source = useRef<HTMLDivElement>(null);
  const people = c.assessment.entities.filter((e) => e.kind === 'taxpayer');
  const [owner, setOwner] = useState(found.owner);
  const [existing, setExisting] = useState<Existing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => dialog.current?.showModal(), []);

  const typed = (owner === BOTH ? people.map((p) => p.id) : [owner]).flatMap((id) => found.typed[id] ?? []);
  const members = people.filter((p) => c.values[`tp.${p.id}.church_member`] === true);
  const church = owner === BOTH && members.length === 1 && found.fields.some((f) => f.suffix === 'capital_church_tax_withheld');
  const notes = [...(found.part ? [bt.partNote(found.part)] : []), ...found.notes.flatMap((note) => bt.notes[note] ?? [])];

  async function accept() {
    if (typed.length > 0 && !existing) {
      source.current?.querySelector('button')?.focus();
      return setError(bt.pick);
    }
    setBusy(true);
    setError(null);
    try {
      await onAccept(owner, typed.length > 0 ? existing : null);
      onClose();
    } catch (e) {
      setError((e instanceof ApiError && bt.blocked[e.message]) || bt.failed);
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} className="proposal bank-proposal" aria-labelledby="bank-found" onClose={onClose}>
      <h2 id="bank-found">{bt.found}</h2>
      <p className="bank-of">{[found.issuer, found.period ?? found.year, found.holders.join(' und ')].filter(Boolean).join(' · ')}</p>
      <div className="proposal-body" tabIndex={0} role="group" aria-labelledby="bank-found">
        {notes.map((note) => (
          <p key={note} className="proposal-note">
            {note}
          </p>
        ))}
        {people.length > 1 && (
          <div className="bank-choice">
            <h3 id="bank-owner">{bt.owner}</h3>
            <ChoiceGroup
              labelledBy="bank-owner"
              options={[...people.map((p, i) => ({ value: p.id, label: p.label || bt.person(i + 1) })), { value: BOTH, label: bt.both }]}
              selected={[owner]}
              disabled={busy}
              onToggle={(value) => (setOwner(value), setExisting(null), setError(null))}
            />
            {owner === BOTH && <p className="bank-soft">{[bt.halves, ...(church ? [bt.church(members[0]?.label ?? '')] : [])].join(' ')}</p>}
          </div>
        )}
        {typed.length > 0 && (
          <div ref={source} className="bank-choice">
            <h3 id="bank-typed">{bt.typed(typed.map((one) => `${one.label} ${formatMoney(one.value)}`).join(', '))}</h3>
            <ChoiceGroup
              variant="list"
              labelledBy="bank-typed"
              options={[
                { value: 'add' as const, label: bt.other, hint: bt.otherHint },
                { value: 'replace' as const, label: bt.same, hint: bt.sameHint },
              ]}
              selected={existing ? [existing] : []}
              disabled={busy}
              onToggle={(value) => (setExisting(value), setError(null))}
            />
          </div>
        )}
        {found.fields.length === 0 ? (
          <p>{bt.nothing}</p>
        ) : (
          <dl className="bank-values">
            {found.fields.map((f) => (
              <div key={f.suffix}>
                <dt>{f.label}</dt>
                <dd>{formatMoney(f.value)}</dd>
                {f.parts.map((part, i) => (
                  <dd key={i} className="bank-part">
                    <Printed line={part} />
                    {f.parts.length > 1 && (
                      <span>
                        {part.minus && <span className="sr-only">{bt.minus} </span>}
                        {part.minus && <span aria-hidden="true">− </span>}
                        {formatMoney(part.amount as string)}
                      </span>
                    )}
                  </dd>
                ))}
              </div>
            ))}
          </dl>
        )}
        {found.attention.length > 0 && (
          <div className="proposal-note">
            <h3>{bt.attention}</h3>
            <ul>
              {found.attention.map((line) => (
                <li key={line.name}>
                  <Task line={line} />
                </li>
              ))}
            </ul>
          </div>
        )}
        {found.unknown.length > 0 && (
          <div className="proposal-note">
            <h3>{bt.unknown}</h3>
            <p>{bt.unknownText}</p>
            <ul>
              {found.unknown.map((line) => (
                <li key={line}>„{line}“</li>
              ))}
            </ul>
          </div>
        )}
        {found.aside.length > 0 && (
          <details className="bank-aside">
            <summary>
              {bt.aside}
              <Icon name="chevron" />
            </summary>
            <ul>
              {found.aside.map((line) => (
                <li key={line.name} className="bank-part">
                  <span>
                    <Printed line={line} />
                    <br />
                    {line.text}
                  </span>
                  {line.amount && <span>{formatMoney(line.amount)}</span>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
      {error && (
        <p role="alert" className="ui-field-error">
          {error}
        </p>
      )}
      <div className="proposal-actions">
        <Button variant="quiet" disabled={busy} onClick={onClose}>
          {bt.cancel}
        </Button>
        <Button variant="primary" disabled={busy} onClick={() => void accept()}>
          {bt.accept}
        </Button>
      </div>
    </dialog>
  );
}

/** The wording on the paper and where it stands. */
function Printed({ line }: { line: PrintedLine }) {
  return (
    <span>
      {line.name}
      {line.zeile && <span className="bank-zeile"> · {bt.zeile(line.zeile)}</span>}
    </span>
  );
}

/** A line that fills no question, and what to do about it. */
export function Task({ line }: { line: PrintedLine & { text: string } }) {
  return (
    <>
      <strong>
        {line.name}
        {line.amount && `: ${formatMoney(line.amount)}`}
      </strong>
      <br />
      {line.text}
    </>
  );
}
