/** The script of the content pages: it answers in the small calculators and is not needed for anything else. */
import { compute, formatCents, type CalculatorName, type Inputs, type Params } from './calculators';
import './site.css';

for (const form of document.querySelectorAll<HTMLFormElement>('form[data-calculator]')) {
  const params = JSON.parse(form.dataset.params as string) as Params;
  const lump = Number(form.dataset.lump);
  const amount = form.querySelector('strong') as HTMLElement;
  const notes = [form.querySelector<HTMLElement>('[data-below]'), form.querySelector<HTMLElement>('[data-above]')];
  const update = () => {
    const cents = compute(form.dataset.calculator as CalculatorName, Object.fromEntries(new FormData(form)) as Inputs, params);
    amount.textContent = formatCents(cents);
    notes.forEach((note, i) => note && (note.hidden = cents > lump === (i === 0)));
  };
  form.addEventListener('input', ({ target }) => {
    if (target instanceof HTMLInputElement && target.dataset.max) {
      const digits = target.value.replace(/\D/g, '');
      target.value = digits === '' ? '' : String(Math.min(Number(digits), Number(target.dataset.max)));
    }
    update();
  });
  form.addEventListener('submit', (event) => event.preventDefault());
  (form.querySelector('fieldset') as HTMLFieldSetElement).disabled = false;
  update();
}
