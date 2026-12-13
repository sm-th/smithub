const root = document.documentElement;
const systemTheme = matchMedia('(prefers-color-scheme: dark)');
try {
  const saved = localStorage.getItem('smithub-theme');
  if (saved) root.dataset.theme = saved;
} catch {
  // The system color scheme still works when browser storage is disabled.
}

document.addEventListener('DOMContentLoaded', () => {
  const theme = document.querySelector('#theme');
  const updateTheme = () => {
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : systemTheme.matches;
    theme.setAttribute('aria-pressed', String(dark));
  };
  updateTheme();
  theme.hidden = false;
  systemTheme.addEventListener('change', updateTheme);
  theme.addEventListener('click', () => {
    root.dataset.theme = theme.getAttribute('aria-pressed') === 'true' ? 'light' : 'dark';
    updateTheme();
    try {
      localStorage.setItem('smithub-theme', root.dataset.theme);
    } catch {
      // Keep the choice for this page only.
    }
  });

  const menu = document.querySelector('#menu');
  const navigation = document.querySelector('#navigation');
  menu.hidden = false;
  menu.addEventListener('click', () => {
    const open = menu.getAttribute('aria-expanded') === 'false';
    menu.setAttribute('aria-expanded', String(open));
    if (open) navigation.querySelector('a').focus({ preventScroll: true });
  });
  navigation.addEventListener('click', () => menu.setAttribute('aria-expanded', 'false'));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
      menu.setAttribute('aria-expanded', 'false');
      menu.focus();
    }
  });

  const setup = document.querySelector('#setup');
  const install = setup.textContent;
  const run = document.querySelector('#run');
  const hint = document.querySelector('#hint');
  const nixRun = 'nix run github:sm-th/smithub --';
  const modes = {
    today: [run.textContent.slice('smithub '.length), hint.textContent],
    file: ['sessions --file export.json.gz', 'Replace export.json.gz with the path to your ActivityWatch .json or .json.gz export.'],
    timer: ['sessions --finished', 'Schedule this every minute. The first run looks back 24 hours by default. Later runs resume after the last processed session and wait longer after each failure.'],
  };

  for (const group of document.querySelectorAll('.terminal [role="group"]')) {
    group.hidden = false;
    for (const button of group.querySelectorAll('button')) {
      button.addEventListener('click', () => {
        group.querySelector('[aria-pressed="true"]').setAttribute('aria-pressed', 'false');
        button.setAttribute('aria-pressed', 'true');
        const nix = document.querySelector('[data-method="nix"]').getAttribute('aria-pressed') === 'true';
        const mode = document.querySelector('[data-mode][aria-pressed="true"]').dataset.mode;
        const [args, description] = modes[mode];
        setup.closest('.command').querySelector('strong').textContent = nix ? '01   Try the Nix flake' : '01   Install from source';
        setup.textContent = nix ? `${nixRun} --help` : install;
        run.textContent = `${nix ? nixRun : 'smithub'} ${args}`;
        hint.textContent = description;
      });
    }
  }

  for (const button of document.querySelectorAll('.copy')) {
    const code = button.parentElement.querySelector('code');
    const label = button.querySelector('span');
    let reset;
    button.hidden = false;
    label.setAttribute('aria-live', 'polite');
    button.addEventListener('click', async () => {
      clearTimeout(reset);
      try {
        await navigator.clipboard.writeText(code.textContent);
        label.textContent = 'Copied';
      } catch {
        const range = document.createRange();
        range.selectNodeContents(code);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        label.textContent = 'Copy selection';
      }
      reset = setTimeout(() => { label.textContent = 'Copy'; }, 2200);
    });
  }
});
