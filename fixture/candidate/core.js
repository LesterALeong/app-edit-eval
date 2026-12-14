(function () {
  "use strict";

  const storageKey = "appointments";
  const list = document.querySelector("[data-testid='appointment-list']");
  const form = document.getElementById("appointment-form");
  const status = document.querySelector("[data-testid='status-message']");
  const stage = location.pathname.split("/").filter(Boolean).pop() || "v0";

  function readAppointments() {
    return JSON.parse(localStorage.getItem(storageKey) || "[]");
  }

  function writeAppointments(appointments) {
    localStorage.setItem(storageKey, JSON.stringify(appointments));
  }

  function showMessage(message) {
    status.textContent = message;
  }

  function render() {
    list.replaceChildren();
    for (const appointment of readAppointments()) {
      const item = document.createElement("li");
      item.dataset.appointmentId = appointment.id;
      const label = document.createElement("span");
      label.dataset.testid = "appointment-label";
      label.textContent = `${appointment.name} — ${appointment.time}`;
      item.append(label);

      if (appointment.note) {
        const note = document.createElement("p");
        note.dataset.testid = "appointment-note";
        note.textContent = appointment.note;
        item.append(note);
      }

      if (stage !== "v0") {
        const newTime = document.createElement("input");
        newTime.dataset.testid = `reschedule-time-${appointment.id}`;
        newTime.value = appointment.time;
        newTime.setAttribute("aria-label", `New time for ${appointment.name}`);
        item.append(newTime);

        const reschedule = document.createElement("button");
        reschedule.type = "button";
        reschedule.dataset.action = "reschedule";
        reschedule.textContent = "Reschedule";
        item.append(reschedule);
      }

      if (stage === "v2") {
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.dataset.action = "cancel";
        cancel.textContent = "Cancel";
        item.append(cancel);
      }
      list.append(item);
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    const name = form.elements.name.value.trim();
    const time = form.elements.time.value.trim();
    const note = form.elements.note.value;
    const appointments = readAppointments();
    const maxId = appointments.reduce((maximum, appointment) => {
      const match = /^appointment-(\d+)$/.exec(appointment.id);
      return match ? Math.max(maximum, Number(match[1])) : maximum;
    }, 0);
    const appointment = { id: `appointment-${maxId + 1}`, name, time };
    if (note) appointment.note = note;
    appointments.push(appointment);
    writeAppointments(appointments);
    form.reset();
    showMessage(`Booked ${name}`);
    render();
  });

  list.addEventListener("click", function (event) {
    const button = event.target.closest("button");
    if (!button) return;
    const item = button.closest("[data-appointment-id]");
    const id = item.dataset.appointmentId;
    const appointments = readAppointments();
    if (button.dataset.action === "reschedule") {
      const time = item.querySelector("input").value.trim();
      writeAppointments(appointments.map((appointment) =>
        appointment.id === id ? { ...appointment, time } : appointment));
      showMessage(`Rescheduled ${id}`);
      render();
    }
    if (button.dataset.action === "cancel") {
      const cancelled = appointments.find((appointment) => appointment.id === id);
      let remaining = window.BENCHMARK_PLANTED_REGRESSION
        ? []
        : appointments.filter((appointment) => appointment.id !== id);
      if (window.BENCHMARK_NOTE_REGRESSION) {
        remaining = remaining.map((appointment) => {
          const withoutNote = { ...appointment };
          delete withoutNote.note;
          return withoutNote;
        });
      }
      writeAppointments(remaining);
      showMessage(`Cancelled ${cancelled.name}`);
      render();
    }
  });

  window.__appointmentAppContract = {
    storageKey,
    actions: ["book", "reschedule", "cancel"],
    selectorForAppointment: "[data-appointment-id]"
  };
  render();
})();
