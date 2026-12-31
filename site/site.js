(() => {
  const {compare, task, models, warm, request} = switching;
  const get = id => document.getElementById(id);
  const context = get('context'), calls = get('calls'), kept = get('kept'), move = get('move');
  const number = n => n.toLocaleString('en-US');
  const cents = usd => (usd*100).toFixed(2)+'¢';
  const amount = usd => usd < .00005 ? 'less than 0.01¢' : cents(usd);
  const requests = n => n+(n===1?' request':' requests');

  function blocks(element, cached) {
    element.querySelectorAll('i').forEach((tile,i)=>tile.classList.toggle('fresh',i>=cached));
  }

  const demo = get('demo');
  const toggle = demo.querySelector('button');
  let away = false;
  toggle.addEventListener('click',()=>{
    away = !away;
    blocks(demo,away ? 0 : 99);
    toggle.textContent = away ? 'Come back' : 'Switch models';
    get('action').textContent = away
      ? 'The new model reads the whole conversation fresh.'
      : 'Back on the original model, the old text is still cached.';
  });

  function showInput(input, label, value) {
    get(label).value = value;
    input.setAttribute('aria-valuetext', value);
  }

  function calculate() {
    const work = {...task, context: +context.value};
    const remaining = +calls.value;
    const model = models[move.value];
    const {staying, moving, first} = compare(work, models.sol, model, remaining, +kept.value/100);
    const a = staying.at(-1), b = moving.at(-1);
    document.querySelector('.print-example').textContent =
      'Example: moving from GPT-6.2 Sol to '+model.name+' with '+number(work.context)+' tokens so far, '+
      requests(remaining)+' left and '+kept.value+'% still cached after the move.';
    showInput(context,'length',number(work.context)+' tokens');
    showInput(calls,'count',String(remaining));
    showInput(kept,'share',kept.value+'%');
    blocks(get('move-stack'), +kept.value);
    get('stay-total').textContent = cents(a);
    get('move-total').textContent = cents(b);
    const verdict = a===b ? 'Both choices cost the same.' :
      (b>a?'Staying':'Switching')+' saves '+amount(Math.abs(b-a))+' over '+requests(remaining)+'.';
    const when = first === null ? 'The move never pays for itself at these prices.' :
      first===1 && b>a ? 'Moving is cheaper at first, but that advantage disappears as the conversation grows.' :
      first===1 ? 'Moving costs less from the first request.' :
      'The move pays for itself after '+requests(first)+'.';
    get('advice').textContent = verdict+' '+when;
  }
  for (const control of [context,calls,kept,move]) control.addEventListener('input',calculate);
  calculate();

  const receipt = get('receipt');
  const buttons = receipt.querySelectorAll('button');
  function priceReceipt(long) {
    const work = {...task, context:long ? 80000 : 5000};
    const costs = [models.sol,models.glm].map(model => cents(request(work,model,0,warm)));
    buttons.forEach((button,i) => button.setAttribute('aria-pressed', Boolean(i)===long));
    receipt.querySelectorAll('.totals td').forEach((price,i) => price.textContent=costs[i]);
    receipt.querySelector('[role=status]').textContent = 'Sol '+costs[0]+', GLM '+costs[1];
  }
  buttons.forEach((button,i) => button.addEventListener('click', () => priceReceipt(Boolean(i))));
  priceReceipt(true);

  // Definitions come from the glossary, so each is written once. Without this script the links still jump there.
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.id = 'tip';
  tip.setAttribute('role','tooltip');
  tip.hidden = true;
  document.body.append(tip);
  let open = null;
  function show(term) {
    if (open && open !== term) hide();
    open = term;
    tip.textContent = document.querySelector(term.getAttribute('href')).nextElementSibling.textContent;
    term.setAttribute('aria-describedby','tip');
    tip.hidden = false;
    const box = term.getClientRects()[0], edge = 16;
    const left = Math.min(Math.max(box.left,edge), document.documentElement.clientWidth-tip.offsetWidth-edge);
    const above = box.top > tip.offsetHeight+12;
    tip.style.left = left+scrollX+'px';
    tip.style.top = scrollY+(above ? box.top-tip.offsetHeight-8 : box.bottom+8)+'px';
  }
  function hide() {
    if (open) open.removeAttribute('aria-describedby');
    open = null;
    tip.hidden = true;
  }
  document.querySelectorAll('.term').forEach(term => {
    let touched = false;
    term.addEventListener('pointerdown', event => {touched = event.pointerType !== 'mouse'});
    term.addEventListener('mouseenter', () => show(term));
    term.addEventListener('mouseleave', event => {if (event.relatedTarget !== tip) hide()});
    term.addEventListener('focus', () => show(term));
    term.addEventListener('blur', hide);
    term.addEventListener('click', event => {if (touched) {event.preventDefault(); show(term)} else hide()});
  });
  tip.addEventListener('mouseleave', hide);
  document.addEventListener('keydown', event => {if (event.key === 'Escape') hide()});
  document.addEventListener('click', event => {if (open && !event.target.closest('.term,.tip')) hide()});
})();
