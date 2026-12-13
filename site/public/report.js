// Fictional session. Each outcome in this example comes from a single task.
const outcomes = [
  {
    status: 'shipped', project: 'Export CLI', what: 'Release v0.4.0 with incremental exports',
    where: 'Release page',
    does: 'The new --since flag exports only records changed after a given date.',
    state: 'Published after a successful second build.',
    problems: ['The signing step ran before the version bump.'],
    how: ['The build now sets the version before it signs the binary.'],
    open: ['Update the Homebrew formula, which still points to v0.3.2.'],
  },
  {
    status: 'done', project: 'Documentation', what: 'Renew the docs domain',
    where: 'Domain registrar',
    does: 'Renewed the domain for another year and enabled automatic renewal.',
    state: 'The registrar confirmed the new expiry date.',
  },
  {
    status: 'in progress', project: 'Documentation', what: 'Move the docs to the new host',
    where: 'Pull request #12',
    does: 'Updated the base URL and added permanent redirects for the old pages.',
    state: 'The preview build passes. The pull request is still open.',
    open: ['Point DNS at the new host, check the redirects, then merge.'],
  },
  {
    status: 'dropped', project: 'Documentation', what: 'Redirect pages in the browser',
    where: 'Local preview',
    does: 'Tested a redirect in the page template. The browser followed it, but the old URL still returned HTTP 200.',
    state: 'Removed the client-side redirect.',
    decisions: ['Use a server-side 301 so search engines can see the move.'],
  },
  {
    status: 'explored', project: 'Documentation', what: 'Compare offline search options',
    where: 'Search documentation',
    does: 'Compared a prebuilt search index with a client-side index built on page load.',
    state: 'No implementation selected.',
    open: ['Measure both approaches against the full set of pages.'],
  },
];

// [task index, focus minutes], in chronological order. No activity data is read.
const periods = [
  [0, 14], [0, 8], [0, 4], [1, 12], [0, 11], [0, 6], [2, 8], [2, 9],
  [2, 17], [3, 6], [3, 7], [4, 8], [4, 5], [2, 12], [4, 14], [4, 9],
];
const date = document.querySelector('#preview time').dateTime;
const start = `${date}T09:00`;
const epoch = Date.parse(`${start}:00Z`) / 1000;
const clock = minutes => new Date((epoch + minutes * 60) * 1000).toISOString().slice(11, 16);
const tasks = outcomes.map((item, index) => ({ id: `${start}/${index + 1}`, minutes: 0, atoms: [] }));
const timeline = document.querySelector('#timeline');
let elapsed = 0;
for (const [index, [taskIndex, minutes]] of periods.entries()) {
  const task = tasks[taskIndex];
  const from = clock(elapsed);
  elapsed += minutes;
  task.from ??= from;
  task.to = clock(elapsed);
  task.minutes += minutes;
  task.atoms.push(`#${index + 1}`);

  const item = outcomes[taskIndex];
  const button = document.createElement('button');
  button.style.flex = `${minutes} 1 0`;
  button.className = item.status.replace(' ', '-');
  button.setAttribute('aria-label', `${from}–${task.to} · ${item.what}`);
  button.setAttribute('aria-controls', `task-${taskIndex}`);
  button.addEventListener('click', () => {
    const row = document.getElementById(`task-${taskIndex}`);
    row.open = true;
    row.querySelector('summary').focus({ preventScroll: true });
    row.scrollIntoView({ block: 'nearest' });
  });
  timeline.append(button);
}
document.querySelector('#counts').textContent = `${periods.length} atoms · ${tasks.length} tasks`;

const session = {
  session: `${date} ${clock(0)}–${clock(elapsed)}`,
  session_start: epoch,
  end: epoch + elapsed * 60,
  atoms: periods.length,
  done: outcomes.map((item, index) => ({
    problems: [], tried: [], how: [], decisions: [], open: [], ...item, tasks: [tasks[index].id],
  })),
  tasks: tasks.map(task => task.id),
};
const fields = { problems: 'Problems', how: 'How it works', decisions: 'Decisions', open: 'Open' };
const template = document.querySelector('#outcome');
const rows = session.done.map((item, index) => {
  const task = tasks[index];
  const row = template.content.firstElementChild.cloneNode(true);
  row.id = `task-${index}`;
  row.className = item.status.replace(' ', '-');
  row.querySelector('.status use').setAttribute('href', `icons.svg#${row.className}`);
  row.querySelector('.status span').textContent = item.status;
  row.querySelector('strong').textContent = item.what;
  row.querySelector('.project').textContent = item.project;
  row.querySelector('.minutes').textContent = `${task.minutes} min`;
  row.querySelector('p').textContent = `${item.does} ${item.state}`;
  for (const [key, label] of Object.entries(fields)) {
    if (!item[key].length) continue;
    const term = document.createElement('dt');
    term.textContent = label;
    const description = document.createElement('dd');
    description.textContent = item[key].join(' ');
    row.querySelector('dl').append(term, description);
  }
  row.querySelector('small').textContent = `${item.project} · ${task.from}–${task.to} · Atoms ${task.atoms.join(', ')}`;
  return row;
});
document.querySelector('#outcomes').replaceChildren(...rows);

// Follow the sessions-<model>.md and .jsonl formats written by smithub/sessions.py.
const markdown = [`# Session ${session.session}`, '', '## Done', ''];
for (const item of session.done) {
  markdown.push('', `### [${item.status}] ${item.project} / ${item.what}`, '',
    item.where, item.does, `_${item.state}_ · ${item.tasks.join(', ')}`);
  for (const [key, label] of Object.entries(fields)) {
    if (item[key].length) markdown.push('', `**${label}**`, ...item[key].map(text => `- ${text}`));
  }
}
markdown.push('', '## Tasks', '');
tasks.forEach((task, index) => {
  const item = outcomes[index];
  markdown.push(`- ${task.from}:00–${task.to}:00 · ${task.minutes} min · ${item.project} / ${item.what} (${task.id})`);
});
const files = { md: markdown.join('\n') + '\n', jsonl: JSON.stringify(session) + '\n' };
const download = document.querySelector('#download');
const source = document.querySelector('#source');
const buttons = document.querySelectorAll('[data-format]');
function show(format) {
  for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.format === format));
  document.querySelector('#preview').hidden = format !== 'preview';
  source.hidden = format === 'preview';
  source.textContent = files[format] ?? '';
  source.scrollTop = 0;
  const extension = format === 'jsonl' ? 'jsonl' : 'md';
  download.title = extension === 'md' ? 'Download Markdown' : 'Download JSONL';
  download.setAttribute('aria-label', download.title);
  download.download = `sessions-example.${extension}`;
  if (download.href) URL.revokeObjectURL(download.href);
  download.href = URL.createObjectURL(new Blob([files[extension]], { type: 'text/plain;charset=utf-8' }));
}
for (const button of buttons) button.addEventListener('click', () => show(button.dataset.format));
show('preview');
document.querySelector('.report-tools').hidden = false;
