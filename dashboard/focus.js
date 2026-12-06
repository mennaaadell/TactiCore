function moveFocus(controls, start, dx, dy) {
  if (!start || !controls.includes(start)) {
    controls[0]?.focus({preventScroll: true});
    return false;
  }
  const origin = start.getBoundingClientRect();
  const x = origin.left + origin.width / 2, y = origin.top + origin.height / 2;
  let best, score = Infinity;
  for (const control of controls) {
    if (control === start) continue;
    const r = control.getBoundingClientRect();
    const deltaX = r.left + r.width / 2 - x, deltaY = r.top + r.height / 2 - y;
    const along = deltaX * dx + deltaY * dy, across = Math.abs(dx ? deltaY : deltaX);
    if (along <= 4) continue;
    const cost = along + 2.2 * across + (across > along ? 5000 : 0);
    if (cost < score) {
      best = control;
      score = cost;
    }
  }
  if (best) {
    best.focus({preventScroll: true});
    best.scrollIntoView({block: 'nearest', inline: 'nearest'});
    return true;
  }
  return false;
}
function isPlayStation(pad) {
  return /054c|dualsense|dualshock|playstation|sony|wireless controller/i.test(pad.id || '') &&
    !/xbox/i.test(pad.id || '');
}

function controllerFocus() {
  let highlighted;
  return (active = null) => {
    let target = active;
    if (active?.matches('[role="combobox"]')) {
      const option = document.getElementById(active.getAttribute('aria-activedescendant') || '');
      target = option?.matches('[role="option"]') && option.checkVisibility()
        ? option : active.closest('[role="group"]') || active;
    } else if (active?.matches('input[type="range"], [role="slider"]')) {
      target = active.closest('[data-testid="stSlider"] [role="group"]') || active;
    } else if (active?.matches('input[type="checkbox"], input[type="radio"]')) {
      target = active.closest('label') || active.labels?.[0] || active;
    } else if (active?.matches('[data-testid="data-grid-canvas"]')) {
      target = active.closest('[data-testid="stDataFrame"]') || active;
    }
    if (target === highlighted) return;
    highlighted?.classList.remove('tc-pad-focus');
    highlighted = target;
    highlighted?.classList.add('tc-pad-focus');
  };
}
