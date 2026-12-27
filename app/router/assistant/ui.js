// Keep all server strings in text nodes, including merchant-supplied clauses.
export const $ = (id) => document.getElementById(id)
export function el(tag, text = '', cls = '') {
  const node = document.createElement(tag)
  node.className = cls
  node.textContent = text
  return node
}
export function box(cls, ...children) {
  const node = el('div', '', cls)
  node.append(...children)
  return node
}
export function button(text, action, cls = 'link') {
  const b = el('button', text, cls)
  b.type = 'button'
  b.onclick = action
  return b
}
export function icon(name) {
  const ns = 'http://www.w3.org/2000/svg'
  const svg = document.createElementNS(ns, 'svg')
  const use = document.createElementNS(ns, 'use')
  svg.setAttribute('class', 'icon')
  svg.setAttribute('aria-hidden', 'true')
  use.setAttribute('href', '#' + name)
  svg.append(use)
  return svg
}
export const money = (value) => (value == null ? '待核实' : '¥' + (value / 100).toFixed(2))
function price(value) {
  const strong = el('strong')
  const [integer, decimal] = (value / 100).toFixed(2).split('.')
  if (integer.length > 4) strong.classList.add('large-sum')
  strong.append(el('span', '¥'), integer, el('span', '.' + decimal))
  return strong
}
export function line(title, value) {
  return box('line', el('span', title), el('b', value))
}
const time = (value) =>
  new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(value))

export function summary(s) {
  const panel = $('slots')
  panel.replaceChildren()
  function item(symbol, label) {
    const tag = el('span')
    tag.append(icon(symbol), label)
    panel.append(tag)
  }
  if (s.when) {
    const formatted = time(s.when)
    const today = time(new Date()).split(' ')[0]
    item('clock', formatted.startsWith(today + ' ') ? '今天 ' + formatted.split(' ')[1] : formatted)
  }
  if (s.people) item('people', s.people + ' 人')
  if (s.category) item(s.category === '火锅' ? 'pot' : 'pin', s.category)
  if (s.budget != null) item('budget', '预算 ¥' + s.budget / 100)
  if (s.member != null) item('people', s.member ? '按会员试算' : '非会员')
  if (s.shop_name || s.shop) item('pin', s.shop_name || s.shop + ' 号店')
  $('area').replaceChildren()
  if (s.action === 'nearby') $('area').append(icon('pin'), '附近 ' + s.radius / 1000 + ' 公里')
}
const names = (shop, ids) =>
  ids.map((id) => shop.offers.find((v) => v.vid === id)?.title || '券 ' + id).join(' + ') || '不用券'

export function receipt(shop, actions, expanded) {
  const card = el('article')
  const title = box('heading', el('h2', shop.name))
  const distance = el('small')
  distance.append(icon('pin'), shop.distance == null ? '指定门店' : '约 ' + shop.distance + ' 米')
  title.append(distance)
  const symbol = box('medallion', icon(actions.category === '火锅' ? 'pot' : 'pin'))
  const quote = shop.review ? null : shop.quote
  const missing = shop.amount == null && !shop.review
  if (!quote || !expanded) {
    card.className = 'compact'
    const reason = shop.review
      ? '条款冲突，需要复核'
      : missing
        ? '需补充适用商品原价'
        : quote
          ? '预计新增支出 ' + money(quote.best.incremental)
          : '暂无可核实的用券方案'
    card.append(
      symbol,
      box('', title, el('p', reason)),
      button(
        missing ? '补充金额' : quote ? '对比方案' : '查看条款',
        () =>
          missing ? actions.editPrice(shop) : quote ? actions.expand() : actions.details(shop, true),
        'plain',
      ),
    )
    if (missing) {
      const name = title.querySelector('h2')
      const link = button(shop.name, () => actions.details(shop, true), 'shop-link')
      link.setAttribute('aria-label', shop.name + '，查看优惠与依据')
      name.replaceChildren(link)
    }
    return card
  }
  card.className = 'receipt'
  title.prepend(symbol)
  if (shop.within_budget != null)
    title.append(
      el(
        'span',
        shop.within_budget ? '✓ 预算内' : '超预算',
        'budget' + (shop.within_budget ? '' : ' over'),
      ),
    )
  const { best, alternative, gap, exact } = quote
  card.append(
    title,
    box(
      'totals',
      box('', el('p', '预计新增支出'), price(best.incremental)),
      el('span', '节省 ' + money(best.saved), 'saving'),
    ),
    box('perf'),
  )
  if (!exact) card.append(el('p', '搜索次数受限，当前为近似方案', 'warning'))
  card.append(line(shop.amount_source === '已发布套餐价' ? '套餐原价' : '消费原价', money(shop.amount)))
  if (shop.eligible_amount !== shop.amount) card.append(line('其中适用优惠', money(shop.eligible_amount)))
  for (const step of best.steps) card.append(line(names(shop, [step.id]), '−' + money(step.discount)))
  if (best.purchase) card.append(line('另购券费用', '+' + money(best.purchase)))
  if (best.sunk) card.append(line('已付成本（不重复计入）', money(best.sunk)))
  if (alternative)
    card.append(
      box(
        'option',
        el('b', '备选方案'),
        el('span', names(shop, alternative.ids) + ' ' + money(alternative.incremental)),
        el('span', '相差 ' + money(gap)),
      ),
    )
  const terms = button('查看适用条款', () => actions.details(shop, true), 'link arrow')
  const actionsRow = box('actions', terms)
  if (shop.offers.some((v) => v.claimable && !v.owned))
    actionsRow.append(button('选择优惠券', () => actions.details(shop, false), 'plain'))
  card.append(actionsRow)
  return card
}

function clauses(rows, highlight) {
  const group = el('details')
  group.append(el('summary', '查看依据 · ' + rows.length + ' 条'))
  for (const d of rows) {
    group.append(
      box(
        'clause' + (highlight && d.fragment === highlight ? ' highlight' : ''),
        el('strong', d.source + ' · ' + d.fragment + ' · 版本 ' + d.version),
        el('p', d.body),
        el('small', d.effective.slice(0, 10) + ' 至 ' + d.expires.slice(0, 10)),
      ),
    )
  }
  return group
}

export function offers(shop, showTerms, preview, highlight) {
  const panel = $('content')
  panel.replaceChildren()
  if (shop.review) panel.append(el('p', '条款存在冲突，请等待门店核实。', 'warning'))
  for (const v of shop.offers) {
    const tag = { yes: '本次可用', no: '本次不可用', unknown: '适用性待核实' }[v.status] || '待核实'
    const name = box('', el('h3', v.title), el('small', '券 ' + v.vid + ' · ' + (v.source || '待核实')))
    const heading = box('bar', name)
    if (v.claimable && !v.owned && !shop.review) {
      const b = button('预览券 ' + v.vid, () => preview(shop, v, b), 'plain')
      heading.append(b)
    } else heading.append(el('small', v.used ? '已核销' : v.owned ? '已领取' : '暂不可领'))
    const row = box('offer', heading, el('p', tag + ' · ' + v.reason, 'status ' + v.status))
    if (v.citations?.length) {
      const info = clauses(v.citations, highlight?.vid === v.vid ? highlight.fragment : null)
      info.open = showTerms
      row.append(info)
    }
    panel.append(row)
  }
  if (shop.quote && !shop.review) {
    const best = shop.quote.best
    const info = el('details')
    info.append(el('summary', '计算明细与费用'))
    for (const s of best.steps)
      info.append(
        el(
          'p',
          names(shop, [s.id]) +
            '　' +
            money(s.before) +
            ' − ' +
            money(s.discount) +
            ' = ' +
            money(s.after),
        ),
      )
    info.append(
      line('券后金额', money(best.checkout)),
      line('另购券费用', money(best.purchase)),
      line('已付成本', money(best.sunk)),
    )
    panel.append(info)
  }
}
