const picker = document.getElementById("flow-picker");
const edges = document.querySelectorAll("#flow-diagram [data-edge]");

function selectStep(step) {
  document.querySelectorAll(".steps button").forEach((button) => {
    if (button === step) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  edges.forEach((edge) => edge.classList.toggle("active", edge.dataset.edge === step.dataset.edge));
}

// Without JavaScript all three flows stay visible, one after another.
function selectFlow(flow) {
  picker.querySelectorAll("button").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.flow === flow));
  });
  document.querySelectorAll("[data-steps]").forEach((steps) => {
    steps.hidden = steps.dataset.steps !== flow;
  });
  selectStep(document.querySelector(`[data-steps="${flow}"] button`));
}

picker.addEventListener("click", (event) => {
  if (event.target.dataset.flow) selectFlow(event.target.dataset.flow);
});
document.querySelectorAll(".steps button").forEach((button) => {
  button.addEventListener("click", () => selectStep(button));
});

selectFlow("upload");
