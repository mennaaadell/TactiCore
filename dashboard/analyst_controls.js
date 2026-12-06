const analystTargets = [
  'a[href]', 'button', 'summary', 'input:not([type="hidden"])', 'select', 'textarea',
  '[role="combobox"]', '[role="slider"]', '[tabindex="0"]',
].join(',');

const analystKeyCodes = {
  ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, Enter: 13, Escape: 27,
};

export default function({parentElement, data}) {
  const shell = parentElement.querySelector('.tc-analyst-shell');
  if (!shell) return;
  const main = shell.closest('[data-testid="stMain"]');
  const sections = shell.querySelector('.tc-analyst-sections');
  const summary = sections.querySelector('summary');
  const menu = sections.querySelector('nav');
  const badge = shell.querySelector('.tc-pad');
  const badgeLabel = badge.querySelector('.tc-pad-label');
  const hints = [...shell.querySelectorAll('.tc-analyst-hints kbd')];
  const rootLinks = [...shell.querySelectorAll('.tc-header-nav a')];
  const rootIndex = rootLinks.findIndex(link => link.getAttribute('aria-current') === 'page');
  const listeners = new AbortController();
  const listen = {signal: listeners.signal};
  const activeSection = data.sections.find(([key]) => key === data.section);
  summary.querySelector('strong').textContent = activeSection[1];
  if (!menu.children.length) {
    for (const [key, title] of data.sections) {
      const link = document.createElement('a');
      link.href = '?page=analyst&section=' + encodeURIComponent(key);
      link.dataset.section = key;
      link.textContent = title;
      menu.append(link);
    }
  }
  for (const link of menu.children) {
    if (link.dataset.section === data.section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }

  let preferences;
  try {
    preferences = JSON.parse(localStorage.getItem('tacticore.preferences') || '{}');
  } catch {
    preferences = {};
  }
  const accent = {blue: '#71c8ff', amber: '#ffc571', violet: '#d6a9ff'}[preferences?.accent];
  if (accent) shell.style.setProperty('--tc-user-accent', accent);

  function activeCombo() {
    return (document.activeElement?.closest('[role="combobox"][aria-expanded="true"]') ||
      document.querySelector('[data-testid="stSelectbox"] [role="combobox"][aria-expanded="true"]') ||
      document.querySelector('[data-testid="stMultiSelect"] [role="combobox"][aria-expanded="true"]'));
  }

  function overlay() {
    return document.querySelector('dialog[open], [role="dialog"][aria-modal="true"], [data-testid="stDialog"] [role="dialog"]');
  }

  function focusable(scope) {
    return [...(scope || document).querySelectorAll(analystTargets)].filter(element =>
      element.tabIndex >= 0 && !element.matches(':disabled,[aria-disabled="true"]') &&
      !element.closest('[inert],[aria-hidden="true"]') &&
      element.checkVisibility({visibilityProperty: true,
        opacityProperty: !element.matches('input[type="checkbox"],input[type="radio"]')}));
  }

  function key(element, value) {
    const keyCode = analystKeyCodes[value];
    element?.dispatchEvent(new KeyboardEvent('keydown', {
      key: value, code: value, keyCode, which: keyCode, bubbles: true, cancelable: true,
    }));
  }

  function closeSections() {
    sections.open = false;
    summary.focus({preventScroll: true});
  }

  function toggleSections() {
    if (sections.open) closeSections();
    else sections.open = true;
  }

  sections.addEventListener('toggle', () => {
    if (!sections.open) return;
    const current = menu.querySelector('[aria-current="page"]');
    current?.focus({preventScroll: true});
    current?.scrollIntoView({block: 'nearest'});
  }, listen);
  document.addEventListener('pointerdown', event => {
    if (sections.open && !sections.contains(event.target)) sections.open = false;
  }, listen);

  function move(direction, dx, dy) {
    const active = document.activeElement;
    const combo = activeCombo();
    const tablist = active.closest('[role="tablist"]');
    if (combo) {
      if (dy) key(combo, direction);
    } else if (tablist && dx && active.matches('[role="tab"]')) {
      const tabs = [...tablist.querySelectorAll('[role="tab"]:not(:disabled):not([aria-disabled="true"])')];
      tabs[(tabs.indexOf(active) + dx + tabs.length) % tabs.length]?.focus();
    } else if (active.matches('[type="range"], [role="slider"]') && dx) {
      key(active, direction);
    } else {
      const scope = overlay() || (sections.open ? menu : main);
      const targets = focusable(scope);
      const start = !targets.includes(active) && scope === main
        ? (summary.getBoundingClientRect().bottom >= 0 ? summary : targets[0])
        : active;
      const moved = moveFocus(targets, start, dx, dy);
      if (!moved && dy && scope === main) {
        if (dy < 0) rootLinks[rootIndex]?.focus();
        else main?.scrollBy(0, 180);
      }
    }
  }

  function choose() {
    const combo = activeCombo();
    if (combo) {
      key(combo, 'Enter');
      return;
    }
    const target = document.activeElement;
    if (target.matches('[role="combobox"]')) {
      key(target, 'ArrowDown');
      if (target.getAttribute('aria-expanded') !== 'true') {
        (target.closest('[data-baseweb="select"]') || target).click();
      }
    } else if (target.matches('input[type="text"],textarea')) {
      key(target, 'Enter');
    } else if (target.matches(analystTargets)) {
      target.click();
    } else {
      summary.focus({preventScroll: true});
    }
  }

  function back(fromController) {
    const combo = activeCombo();
    const dialog = overlay();
    if (combo || dialog) {
      if (fromController) {
        const close = dialog?.querySelector('button[aria-label="Close"]');
        if (!combo && close) close.click();
        else key(combo || document.activeElement, 'Escape');
      }
      return false;
    }
    if (sections.open) closeSections();
    else (main?.querySelector('.tc-insight-close') || rootLinks[0])?.click();
    return true;
  }

  const directions = [
    ['ArrowUp', 0, -1, 12], ['ArrowDown', 0, 1, 13],
    ['ArrowLeft', -1, 0, 14], ['ArrowRight', 1, 0, 15],
  ];
  document.addEventListener('keydown', event => {
    if (!event.isTrusted || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.key === 'Escape' && !event.repeat && back(false)) {
      event.preventDefault();
      return;
    }
    if (event.target.closest?.('input,select,textarea,[contenteditable],[role="slider"],[role="tablist"]') ||
        activeCombo() || overlay()) return;
    if (event.code === 'KeyT' && !event.repeat) {
      event.preventDefault();
      toggleSections();
    } else if (shell.contains(event.target)) {
      const direction = directions.find(([name]) => name === event.key);
      if (direction) {
        event.preventDefault();
        move(...direction.slice(0, 3));
      }
    }
  }, listen);

  function inputMode(label, state, pad) {
    if (badgeLabel.textContent !== label) badgeLabel.textContent = label;
    badge.dataset.state = state;
    const labels = pad ? (isPlayStation(pad) ? ['D-pad', '×', '○', '△'] : ['D-pad', 'A', 'B', 'Y'])
      : ['↔ ↑↓', 'Enter', 'Esc', 'T'];
    hints.forEach((hint, i) => {
      if (hint.textContent !== labels[i]) hint.textContent = labels[i];
    });
    const closeHint = main?.querySelector('.tc-insight-close small');
    if (closeHint && closeHint.textContent !== labels[2]) closeHint.textContent = labels[2];
  }

  const showControllerFocus = controllerFocus();
  let previous;
  let frame;
  let gamepadAvailable = typeof navigator.getGamepads === 'function';
  const repeatAfter = {};
  function poll() {
    cancelAnimationFrame(frame);
    if (document.hidden) {
      previous = null;
      showControllerFocus();
      return;
    }
    let pad;
    if (gamepadAvailable) {
      try {
        pad = Array.from(navigator.getGamepads()).find(device => device?.connected && device.mapping === 'standard');
      } catch (error) {
        if (error.name !== 'SecurityError') throw error;
        gamepadAvailable = false;
      }
    }
    if (!pad) {
      previous = null;
      showControllerFocus();
      inputMode(gamepadAvailable ? 'No Controller' : 'Controller Unavailable',
        gamepadAvailable ? 'idle' : 'unavailable');
      return;
    }
    inputMode('Controller Connected', 'connected', pad);
    const dialog = overlay();
    const active = document.activeElement;
    if (dialog && (active === dialog || !dialog.contains(active))) {
      focusable(dialog)[0]?.focus({preventScroll: true});
    } else if (!dialog && (active === document.body || active === main)) {
      summary.focus({preventScroll: true});
    }
    const pressed = index => Boolean(pad.buttons[index]?.pressed);
    const deadzone = Number(preferences?.deadzone) || .6;
    const [x = 0, rawY = 0, , rawScroll = 0] = pad.axes;
    const sign = preferences?.invertY ? -1 : 1;
    const y = rawY * sign, scroll = rawScroll * sign;
    const buttons = pad.buttons.map(button => button.pressed);
    const directional = [y < -deadzone, y > deadzone, x < -deadzone, x > deadzone];
    for (const [i, [direction, dx, dy, button]] of directions.entries()) {
      directional[i] ||= pressed(button);
      if (previous?.index !== pad.index || !directional[i]) continue;
      const now = performance.now();
      if (!previous.directional[i] || now >= repeatAfter[i]) {
        move(direction, dx, dy);
        repeatAfter[i] = now + (previous.directional[i] ? 145 : 340);
      }
    }
    if (previous?.index === pad.index) {
      const justPressed = index => buttons[index] && !previous.buttons[index];
      if (justPressed(1)) back(true);
      else if (justPressed(0)) choose();
      else if (justPressed(3)) {
        if (!activeCombo() && !overlay()) toggleSections();
      } else if (justPressed(4) || justPressed(5)) {
        if (!activeCombo() && !overlay() && !sections.open) {
          rootLinks[(rootIndex + (justPressed(4) ? -1 : 1) + rootLinks.length) % rootLinks.length]?.click();
        }
      }
    }
    if (Math.abs(scroll) > .18) {
      (overlay() || (sections.open ? menu : main))?.scrollBy(0, Math.sign(scroll) * Math.abs(scroll) ** 1.3 * 22);
    }
    const focused = document.activeElement;
    showControllerFocus(focused !== document.body && (main?.contains(focused) || overlay()?.contains(focused))
      ? focused : null);
    previous = {index: pad.index, directional, buttons};
    frame = requestAnimationFrame(poll);
  }

  window.addEventListener('gamepadconnected', poll, listen);
  window.addEventListener('gamepaddisconnected', poll, listen);
  window.addEventListener('focus', poll, listen);
  document.addEventListener('visibilitychange', poll, listen);
  poll();
  return () => {
    listeners.abort();
    cancelAnimationFrame(frame);
    showControllerFocus();
  };
}
