"use strict";

const form = document.querySelector("#task-form");
const input = document.querySelector("#task-input");
const list = document.querySelector("#task-list");
const status = document.querySelector("#task-status");
const empty = document.querySelector("#empty");
const clearCompleted = document.querySelector("#clear-completed");

function updateSummary() {
  const checks = Array.from(list.querySelectorAll('input[type="checkbox"]'));
  const count = checks.filter((check) => check.checked).length;
  status.textContent = `완료 ${count} / ${checks.length}`;
  empty.hidden = checks.length !== 0;
  clearCompleted.disabled = count === 0;
}

function addTask(text) {
  const row = document.createElement("li");
  const label = document.createElement("label");
  const check = document.createElement("input");
  const title = document.createElement("span");
  const remove = document.createElement("button");

  check.type = "checkbox";
  title.textContent = text;
  label.append(check, title);
  remove.type = "button";
  remove.className = "secondary";
  remove.textContent = "삭제";
  remove.setAttribute("aria-label", `삭제: ${text}`);
  row.append(label, remove);
  list.append(row);

  check.addEventListener("change", () => {
    row.classList.toggle("done", check.checked);
    updateSummary();
  });
  remove.addEventListener("click", () => {
    row.remove();
    updateSummary();
    input.focus();
  });
  updateSummary();
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || text.length > 80) {
    status.textContent = "80자 이하의 할 일을 입력하세요.";
    input.focus();
    return;
  }
  addTask(text);
  input.value = "";
  input.focus();
});

clearCompleted.addEventListener("click", () => {
  for (const check of list.querySelectorAll('input[type="checkbox"]:checked')) {
    check.closest("li").remove();
  }
  updateSummary();
  input.focus();
});

updateSummary();
