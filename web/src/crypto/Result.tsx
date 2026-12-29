import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ActionBar, BackLink, focusInvalid } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { formatMoney, parseMoney, signOf } from '../money';
import { t } from '../texts';
import { Button, ChoiceGroup, Field, Icon, TextInput } from '../ui';
import { cryptoApi, type Coin, type CoinSale, type CryptoView } from './api';
import type { PageProps } from './CryptoPage';
import { ct } from './texts';

const r = ct.result;
const isZero = (amount: string | null | undefined) => !amount || signOf(amount) === 0;
const plain = (amount: string) => formatMoney(amount.replace('-', ''));
/** A limit of the law is a whole number of euros. */
const whole = (amount: string) => formatMoney(amount).replace(',00', '');

/** The sales a person knows of; a free fee in coins is only noise. */
const shownSales = (coin: Coin) => coin.sales.filter((s) => s.kind !== 'coin_fee' || s.state !== 'free');

/** The verdict of the year: what the sales mean for the tax, and why. */
export function verdict(view: CryptoView, year: number): { amount?: string; title: string; text: string } {
  const sales = view.limits?.sales;
  const own = view.methods[view.method] ?? '0';
  const net = sales?.net ?? own;
  if (signOf(net) < 0) return { title: r.loss(plain(net)), text: r.lossText };
  if (signOf(net) === 0) {
    const all = view.coins.flatMap(shownSales);
    return { title: r.nothing, text: all.length === 0 ? r.noSale(year) : all.every((s) => s.state === 'free') ? r.held : r.even };
  }
  if (!sales || sales.taxable === null) return { title: r.gain(plain(net)), text: r.gainText };
  if (signOf(sales.taxable) > 0) return { amount: plain(sales.taxable), title: r.counts, text: r.allCounts(whole(sales.limit)) };
  return { title: r.free, text: r.below(plain(net), whole(sales.limit)) };
}

export function Result(props: PageProps) {
  const { id, person, about, year, view, onView, go } = props;
  const client = useQueryClient();
  const [others, setOthers] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const taking = view.taking ?? {};
  const asked = Object.keys(taking).filter((name) => taking[name]?.ask);
  const { amount, title, text } = verdict(view, year);
  const rewards = view.limits?.rewards;
  const choice = view.methods.average !== view.methods.fifo;

  async function run(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      await work();
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }

  async function take() {
    const wrong: Record<string, string> = {};
    const given: Record<string, string> = {};
    for (const name of asked) {
      const parsed = parseMoney(others[name] ?? '');
      if (!parsed.ok || parsed.value.startsWith('-')) wrong[name] = t.errors.amount;
      else given[name] = parsed.value;
    }
    setErrors(wrong);
    if (Object.keys(wrong).length > 0) return focusInvalid(document.querySelector<HTMLElement>('.crypto'));
    await run(async () => {
      const stored = await cryptoApi.take(id, person, given);
      onView(stored.crypto);
      client.setQueryData(['facts', id], stored.facts);
      void client.invalidateQueries({ queryKey: ['result', id] }).then(() => client.invalidateQueries({ queryKey: ['why', id] }));
      go('frei');
    });
  }

  return (
    <div className="step">
      <Heading title={r.title(year)} about={about} group="money" />
      <section className="ledger crypto-verdict" aria-live="polite">
        <h2>
          {amount && <mark>{amount}</mark>} {title}
        </h2>
        <p>{text}</p>
        {!isZero(taking.private_sales_gains?.others) && <p className="crypto-soft">{r.withOthers}</p>}
        {rewards && !isZero(taking.crypto_services_income?.crypto) && (
          <p>
            {isZero(rewards.taxable) && rewards.taxable !== null
              ? r.rewardsFree(plain(taking.crypto_services_income!.crypto), whole(rewards.limit))
              : r.rewardsCount(plain(taking.crypto_services_income!.crypto))}
          </p>
        )}
      </section>
      {view.coins.length > 0 && (
        <section aria-labelledby="crypto-coins">
          <h2 id="crypto-coins" className="crypto-heading">
            {r.coins}
          </h2>
          <div className="ledger crypto-where">
            {view.coins.map((coin) => (
              <CoinLine key={coin.coin} coin={coin} />
            ))}
          </div>
        </section>
      )}
      {asked.length > 0 && (
        <div className="ledger">
          {asked.map((name) => (
            <div key={name} className="row">
              <Field
                htmlFor={`others-${name}`}
                label={r.others[name]}
                hint={taking[name]?.stored ? r.othersHint(formatMoney(taking[name]!.stored!)) : r.othersConflict}
                error={errors[name]}
              >
                <TextInput
                  id={`others-${name}`}
                  unit="€"
                  inputMode="decimal"
                  autoComplete="off"
                  value={others[name] ?? ''}
                  aria-invalid={errors[name] ? true : undefined}
                  aria-describedby={errors[name] ? `others-${name}-err` : undefined}
                  onChange={(e) => {
                    setOthers((old) => ({ ...old, [name]: e.target.value }));
                    setErrors(({ [name]: _, ...rest }) => rest);
                  }}
                />
              </Field>
            </div>
          ))}
        </div>
      )}
      {choice && (
        <div className="ledger crypto-how">
          <Field labelId="crypto-method" label={r.method} hint={r.methodHint}>
            <ChoiceGroup
              variant="list"
              labelledBy="crypto-method"
              disabled={busy}
              selected={[view.method]}
              options={(['average', 'fifo'] as const).map((value) => ({ value, label: r[value], hint: view.methods[value] === null ? undefined : r.methodResult(formatMoney(view.methods[value]!)) }))}
              onToggle={(method) => void run(async () => onView(await cryptoApi.answer(id, person, { method })))}
            />
          </Field>
        </div>
      )}
      <details className="more">
        <summary>
          <span>{r.how}</span>
          <span className="more-names">{r.howHint}</span>
          <Icon name="chevron" />
        </summary>
        <div className="ledger crypto-how">
          {r.howText.map((line) => (
            <p key={line}>{line}</p>
          ))}
        </div>
      </details>
      <ActionBar>
        {failed && (
          <p role="alert" className="ui-field-error">
            {ct.failed}
          </p>
        )}
        <div className="action-row">
          <BackLink to={`/fall/${id}/krypto/${person}`} />
          <Button variant="primary" className="primary" busy={busy} busyText={t.step.saving} onClick={() => void take()}>
            {r.take}
          </Button>
        </div>
      </ActionBar>
    </div>
  );
}

const STEP = 20;

/** One coin: the outcome on the line, every sale with its reason behind it. */
function CoinLine({ coin }: { coin: Coin }) {
  const [shown, setShown] = useState(STEP);
  const sales = shownSales(coin);
  const facts = [
    ...(isZero(coin.bought) ? [] : [r.bought(coin.coin, coin.bought)]),
    ...(isZero(coin.received) ? [] : [r.received(coin.coin, coin.received)]),
    ...(sales.length === 0 ? [] : [r.sold(coin.coin, coin.sold)]),
  ];
  const outcome = sales.length === 0 ? r.none : sales.every((s) => s.state === 'free') ? r.taxFree : coin.gain === null ? '' : signOf(coin.gain) < 0 ? r.loss(plain(coin.gain)) : r.gain(plain(coin.gain));
  const head = (
    <>
      <span>
        <strong>{coin.coin}</strong>
        <span className="crypto-soft">{facts.join(' · ')}</span>
      </span>
      <span className="crypto-outcome">{outcome}</span>
    </>
  );
  if (sales.length === 0) return <div className="row crypto-coin">{head}</div>;
  return (
    <details className="row">
      <summary className="crypto-coin">
        {head}
        <Icon name="chevron" />
      </summary>
      <ul className="crypto-sales">
        {sales.slice(0, shown).map((sale) => (
          <Sale key={sale.event} sale={sale} />
        ))}
      </ul>
      {sales.length > shown && (
        <Button variant="quiet" onClick={() => setShown(shown + STEP * 5)}>
          {r.moreSales(sales.length - shown)}
        </Button>
      )}
      {!isZero(coin.rewards) && <p className="crypto-soft">{r.rewards(formatMoney(coin.rewards))}</p>}
    </details>
  );
}

function Sale({ sale }: { sale: CoinSale }) {
  return (
    <li>
      <div>
        <strong>{r.sale(sale)}</strong>
        <span className="crypto-outcome">{sale.state === 'free' ? r.taxFree : sale.gain === null ? '' : formatMoney(sale.gain)}</span>
      </div>
      <p className="crypto-soft">{r.on(sale)}</p>
      <p>{r.reason(sale)}</p>
      {sale.state !== 'free' && sale.proceeds !== null && sale.cost !== null && (
        <p className="crypto-soft">
          {r.sum(formatMoney(sale.proceeds), formatMoney(sale.cost))}. {sale.price_from === 'prices' && r.fromPrices}
        </p>
      )}
    </li>
  );
}
