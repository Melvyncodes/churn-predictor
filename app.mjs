import { estimate } from "./model.mjs";
const form = document.querySelector("form");
const result = document.querySelector("output");
function update(event) {
  event?.preventDefault();
  try {
    const a = form.elements.first.valueAsNumber;
    const b = form.elements.second.valueAsNumber;
    const {count, percent} = estimate(a, b);
    result.textContent = count + " of 3 similar accounts cancelled (" + percent + "%).";
  } catch (error) {
    result.textContent = error.message;
  }
}
form.addEventListener("submit", update);
update();
