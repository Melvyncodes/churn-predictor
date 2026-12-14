import { compareAccounts } from './model.mjs';

const form = document.querySelector('form');
const result = document.querySelector('output');
const details = document.querySelector('#details');
const tally = document.querySelector('#tally');
const matches = document.querySelector('#matches');
const profile = document.querySelector('#scenario');

function update(event) {
  event?.preventDefault();
  try {
    const { neighbors, count, percent } = compareAccounts(form.elements.first.valueAsNumber, form.elements.second.valueAsNumber);
    result.textContent = percent + '% · ' + count + ' of 3 cancelled';
    tally.replaceChildren(...neighbors.map(account => {
      const mark = document.createElement('span');
      mark.className = account.cancelled ? 'cancelled' : '';
      return mark;
    }));
    matches.replaceChildren(...neighbors.map(({ idle, frequency, cancelled: ended }) => {
      const row = document.createElement('tr');
      for (const value of [idle, frequency, ended ? 'Cancelled' : 'Retained']) {
        row.insertCell().textContent = value;
      }
      return row;
    }));
    details.hidden = false;
  } catch (error) {
    result.textContent = error.message;
    details.hidden = true;
  }
}

profile.addEventListener('change', () => {
  if (!profile.value) return;
  [form.elements.first.value, form.elements.second.value] = profile.value.split(',');
  update();
});
form.addEventListener('input', event => { if (event.target !== profile) profile.value = ''; });
form.addEventListener('submit', update);
update();
