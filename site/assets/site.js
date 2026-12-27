// Copy buttons and the benchmark chart. Pages work without this file.
for (const block of document.querySelectorAll('pre[data-language]')) {
  const button = document.createElement('button');
  button.className = 'copy';
  button.type = 'button';
  button.textContent = 'Copy';
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(block.querySelector('code').textContent);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Copy failed';
    }
    setTimeout(() => { button.textContent = 'Copy'; }, 1500);
  };
  block.append(button);
}

for (const chart of document.querySelectorAll('.chart')) {
  const units = JSON.parse(chart.dataset.units);
  const buttons = chart.querySelectorAll('button');
  for (const button of buttons) {
    button.onclick = () => {
      const metric = button.dataset.metric;
      const read = (bar) => Number(bar.getAttribute('data-' + metric.replaceAll('_', '-')));
      for (const other of buttons) other.setAttribute('aria-pressed', String(other === button));
      for (const group of chart.querySelectorAll('.group')) {
        const bars = [...group.querySelectorAll('.bar')];
        const top = Math.max(...bars.map(read));
        for (const bar of bars) {
          bar.querySelector('i').style.width = 100 * read(bar) / top + '%';
          const digits = metric === 'cpu_ms' ? 1 : 0;
          bar.querySelector('b').textContent = read(bar).toLocaleString('en-US',
            { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' ' + units[metric];
        }
      }
    };
  }
}
