import { $, el, icon, box, line, button, money, summary, receipt, offers } from './ui.js'

const mobile = matchMedia('(max-width:900px)')
let token = '',
  revision = 0,
  loginAction = null,
  selection = null,
  timer,
  cooldown,
  locating = 0
let decision = null,
  selectedShop = 0,
  originalQuery = null,
  lastChoice = null
const active = new Map()
const show = (id, ...nodes) => $(id).replaceChildren(...nodes)
const notice = (...nodes) => show('notice', ...nodes)
const statusText = { pending: '排队中', created: '已落库', review: '等待复核', rejected: '未通过' }
function cancel(key) {
  active.get(key)?.abort()
  active.delete(key)
}
function errorText(data) {
  const v = data.errorMsg || data.msg || data.detail || data.message
  if (Array.isArray(v)) return v.map((e) => e.msg || e).join('，')
  return typeof v === 'string' ? v : '服务暂时不可用，请稍后重试。'
}
async function api(path, body, key = path) {
  cancel(key)
  const ctrl = new AbortController()
  active.set(key, ctrl)
  const auth = token
  const timeout = setTimeout(() => ctrl.abort('timeout'), 20000)
  try {
    const response = await fetch(path, {
      method: body ? 'POST' : 'GET',
      signal: ctrl.signal,
      cache: 'no-store',
      headers: {
        ...(auth ? { Authorization: auth } : {}),
        ...(body ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    })
    const data = await response.json()
    if (auth !== token || ctrl.signal.aborted) throw new DOMException('取消', 'AbortError')
    if (response.status === 401 && auth) {
      clearSession(false)
      requestLogin(null, '登录已过期，请重新登录。')
      throw new DOMException('登录过期', 'AbortError')
    }
    if (!response.ok || data.success === false)
      throw Object.assign(new Error(errorText(data)), { status: response.status })
    return data.success === true ? data.data : data
  } catch (e) {
    if (ctrl.signal.aborted) {
      if (ctrl.signal.reason !== 'timeout') throw new DOMException('取消', 'AbortError')
      throw new Error('等待超时，请检查连接。')
    }
    if (e instanceof TypeError || e instanceof SyntaxError) throw new Error('连接中断，请检查网络。')
    throw e
  } finally {
    clearTimeout(timeout)
    if (active.get(key) === ctrl) active.delete(key)
  }
}
async function busy(b, action, onError = (err) => notice(err.message)) {
  if (b.disabled) return
  b.disabled = true
  b.setAttribute('aria-busy', 'true')
  try {
    await action()
  } catch (err) {
    if (err.name !== 'AbortError') onError(err)
  } finally {
    b.disabled = false
    b.removeAttribute('aria-busy')
  }
}
$('login').addEventListener('cancel', () => {
  loginAction = null
  cancel('/user/login')
})
$('login')
  .querySelector('.close')
  .addEventListener('click', () => {
    loginAction = null
    cancel('/user/login')
  })
function open(id) {
  if (!$(id).open) $(id).showModal()
}
function dismiss() {
  for (const d of document.querySelectorAll('dialog[open]')) d.close()
}
document.querySelectorAll('dialog .close').forEach((b) => (b.onclick = () => b.closest('dialog').close()))
function requestLogin(action, msg = '') {
  loginAction = action
  show('loginStatus', msg || ($('sms').disabled ? '验证码已发送，请在有效期内填写。' : ''))
  open('login')
}
function clearSession(explicit) {
  for (const k of active.keys()) cancel(k)
  token = ''
  revision++
  locating++
  $('locate').disabled = false
  clearInterval(cooldown)
  loginAction = null
  decision = null
  originalQuery = null
  lastChoice = null
  invalidatePreview()
  dismiss()
  $('signinForm').reset()
  $('lookup').reset()
  $('redeem').onclick = null
  show('useText')
  show('detailTitle')
  $('account').textContent = '登录'
  show('loginStatus')
  $('sms').disabled = false
  $('sms').textContent = '获取验证码'
  for (const id of [
    'wallet',
    'flash',
    'orderStatus',
    'useStatus',
    'lookupStatus',
    'content',
    'slots',
    'lng',
    'lat',
    'geo',
  ]) {
    if (['lng', 'lat'].includes(id)) $(id).value = ''
    else show(id)
  }
  if (explicit) {
    $('finder').reset()
    show('basket')
    $('price').disabled = false
    $('coords').hidden = true
    $('position').setAttribute('aria-expanded', 'false')
  }
  edit()
}
$('account').onclick = () => {
  if (!token) return requestLogin(null)
  void busy($('account'), async () => {
    try {
      await api('/user/logout', {})
      clearSession(true)
      notice('已退出登录。')
    } catch (e) {
      clearSession(true)
      notice('已清除本机登录信息，请稍后确认会话状态。')
    }
  })
}
$('sms').onclick = () => {
  if (!$('phone').reportValidity()) return
  const b = $('sms')
  void busy(
    b,
    async () => {
      await api('/user/code?phone=' + encodeURIComponent($('phone').value), {})
      const until = Date.now() + 60000
      show('loginStatus', '请在 60 秒内填写验证码。')
      $('code').focus()
      function tick() {
        const left = Math.ceil((until - Date.now()) / 1000)
        b.disabled = left > 0
        b.textContent = left > 0 ? left + ' 秒后重发' : '重新获取'
        if (left <= 0) {
          clearInterval(cooldown)
          show('loginStatus', '验证码已过期，请重新获取。')
        }
      }
      clearInterval(cooldown)
      cooldown = setInterval(tick, 500)
      tick()
    },
    (e) => show('loginStatus', e.message),
  ).then(() => {
    if (b.textContent.includes('秒')) b.disabled = true
  })
}
$('signinForm').onsubmit = (e) => {
  e.preventDefault()
  void busy(
    $('signin'),
    async () => {
      token = await api('/user/login', { phone: $('phone').value, code: $('code').value })
      $('account').textContent = '退出'
      $('login').close()
      clearInterval(cooldown)
      $('signinForm').reset()
      const action = loginAction
      loginAction = null
      action?.()
    },
    (err) => show('loginStatus', err.message),
  )
}

function edit() {
  revision++
  cancel('query')
  cancel('explain')
  invalidatePreview()
  decision = null
  originalQuery = null
  document.body.classList.remove('has-results')
  $('editor').hidden = false
  $('conditions').hidden = true
  $('start').hidden = false
  $('ask').textContent = '查找优惠'
  show('result')
  show('area')
  document.querySelector('.headline h1').textContent = '附近优惠'
  notice()
  resizeInput()
}
$('modify').onclick = () => {
  edit()
  $('question').focus()
}
function resizeInput() {
  const q = $('question')
  q.style.height = 'auto'
  q.style.height = Math.min(145, q.scrollHeight + 2) + 'px'
}
$('question').oninput = resizeInput
$('finder').addEventListener('input', (e) => {
  if (['lng', 'lat', 'merchant'].includes(e.target.id)) {
    locating++
    $('locate').disabled = false
    show('geo')
  }
  if (decision || active.has('query')) edit()
})
$('start')
  .querySelectorAll('button')
  .forEach(
    (b) =>
      (b.onclick = () => {
        if (active.has('query')) edit()
        $('question').value = b.textContent
        resizeInput()
        $('question').focus()
      }),
  )
$('position').onclick = () => {
  $('coords').hidden = !$('coords').hidden
  $('position').setAttribute('aria-expanded', String(!$('coords').hidden))
  if (!$('coords').hidden) $('lng').focus()
}
$('locate').onclick = () => {
  const id = ++locating
  const failed = () => {
    if (id !== locating) return
    show('geo', '无法获取当前位置。可改填门店名、编号或手动定位。')
    $('locate').disabled = false
  }
  if (!navigator.geolocation) return failed()
  $('locate').disabled = true
  show('geo', '正在定位…')
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      if (id !== locating) return
      $('locate').disabled = false
      $('lng').value = String(coords.longitude)
      $('lat').value = String(coords.latitude)
      $('merchant').value = ''
      show('geo', '已获取当前位置，附近门店距离仅供参考。')
      if (active.has('query') || decision) edit()
    },
    failed,
    { timeout: 9000, maximumAge: 60000 },
  )
}
function cents(input) {
  const value = input.value.trim()
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(value)) throw Error('金额须为非负数字，最多保留两位小数。')
  const [integer, dec = ''] = value.split('.')
  const price = Number(integer) * 100 + Number(dec.padEnd(2, '0'))
  if (price > 100000000) throw Error('请核实金额，最高支持 100 万元。')
  return price
}
$('addLine').onclick = () => {
  if (active.has('query')) edit()
  if ($('basket').childElementCount >= 64) return notice('消费明细最多 64 项。')
  const row = box('field-row')
  for (const [label, key, type] of [
    ['品类', 'category', 'text'],
    ['单价（元）', 'unit_price', 'decimal'],
    ['数量', 'quantity', 'numeric'],
    ['适用优惠', 'eligible', 'checkbox'],
  ]) {
    const part = el('label', label)
    const input = el('input')
    input.name = key
    if (type === 'checkbox') {
      input.type = 'checkbox'
      input.checked = true
      part.className = 'include'
    } else input.inputMode = type
    if (key === 'quantity') input.value = '1'
    if (key === 'category') input.maxLength = 32
    part.append(input)
    row.append(part)
  }
  row.append(
    button('移除', () => {
      if (active.has('query')) edit()
      row.remove()
      $('price').disabled = !!$('basket').childElementCount
    }),
  )
  $('basket').append(row)
  $('price').disabled = true
  row.querySelector('input').focus()
}
function query() {
  let text = $('question').value.trim()
  const name = $('merchant').value.trim()
  if (!text) throw Error('请填写优惠问题。')
  const shopId = /^\d+$/.test(name)
  if (name) {
    text = text.replaceAll('附近', '')
    if (shopId && (Number(name) < 1 || Number(name) > 2147483647)) throw Error('请核实门店编号。')
    if (shopId) {
      const stores = [...text.matchAll(/(?:店铺|门店|商家|店号)\s*(\d+)|(\d+)\s*号店/g)]
      if (stores.some(m => Number(m[1] || m[2]) !== Number(name)))
        throw Error('问题中的门店与指定编号不一致，请核对。')
      if (!stores.length) text += ' ' + name + '号店'
    } else if (!text.includes('「' + name + '」')) text += ' 「' + name + '」'
  }
  const lng = $('lng').value.trim(),
    lat = $('lat').value.trim()
  if (
    !name &&
    (lng || lat) &&
    (!lng ||
      !lat ||
      !Number.isFinite(+lng) ||
      !Number.isFinite(+lat) ||
      Math.abs(+lng) > 180 ||
      Math.abs(+lat) > 85.05112878)
  )
    throw Error('请同时填写有效经纬度，经度 ±180，纬度 ±85.05。')
  if (text.includes('附近') && !lng) throw Error('请先使用当前位置、手动定位或填写指定门店。')
  const basket = Array.from($('basket').children, (row) => {
    const input = (n) => row.querySelector('[name=' + n + ']')
    const category = input('category').value.trim(),
      quantity = Number(input('quantity').value)
    if (!category || !Number.isInteger(quantity) || quantity < 1 || quantity > 1000)
      throw Error('请填写商品品类和 1 至 1000 之间的整数数量。')
    return {
      category,
      quantity,
      unit_price: cents(input('unit_price')),
      eligible: input('eligible').checked,
    }
  })
  if (text.length > 512) throw Error('问题和门店信息合计不能超过 512 字。')
  return {
    text,
    basket,
    x: !name && lng ? +lng : null,
    y: !name && lat ? +lat : null,
    shop_name: !shopId && name ? name : null,
    amount: basket.length || !$('price').value.trim() ? null : cents($('price')),
    member: $('member').value ? $('member').value === 'yes' : null,
  }
}
function run() {
  if (selection?.sending || active.has('query')) return
  if (!token) return requestLogin(run)
  void busy(
    $('ask'),
    async () => {
      const payload = query()
      const id = ++revision
      locating++
      $('locate').disabled = false
      invalidatePreview()
      show('result')
      decision = null
      originalQuery = null
      notice('正在核对门店与优惠条件…', button('取消', edit))
      const data = await api('/claim/decision', payload, 'query')
      if (id !== revision) return
      if (!data.shops?.length || data.action === 'clarify') {
        edit()
        const msg = data.missing?.join('，') || '没有可用方案，请修改条件。'
        notice(msg)
        if (msg.includes('同名门店')) {
          $('merchant').focus()
          for (const choice of msg.matchAll(/(\d+)号店/g)) {
            $('notice').append(
              button(
                choice[0],
                () => {
                  $('merchant').value = choice[1]
                  run()
                },
                'plain',
              ),
            )
          }
        }
        return
      }
      decision = data
      originalQuery = payload
      selectedShop = 0
      notice()
      $('start').hidden = true
      $('editor').hidden = true
      $('conditions').hidden = false
      $('ask').textContent = '重新试算'
      document.querySelector('.headline h1').textContent =
        data.slots.action === 'nearby' ? '附近优惠' : '优惠试算'
      summary(data.slots)
      document.body.classList.add('has-results')
      draw()
      window.scrollTo(0, 0)
    },
    (err) => {
      edit()
      notice(err.message)
    },
  )
}
$('finder').onsubmit = (e) => {
  e.preventDefault()
  run()
}
$('question').onkeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault()
    run()
  }
}
window.addEventListener('resize', resizeInput)
resizeInput()

function draw() {
  const selected = decision.shops[selectedShop]
  const panel = $('result')
  const others = box('other-shops')
  panel.replaceChildren()
  for (const shop of [selected, ...decision.shops.filter((s) => s !== selected)]) {
    const target = shop === selected ? panel : others
    target.append(
      receipt(
        shop,
        {
          category: decision.slots.category,
          expand: () => {
            invalidatePreview()
            selectedShop = decision.shops.indexOf(shop)
            draw()
            window.scrollTo(0, 0)
          },
          editPrice: (store) => {
            edit()
            $('merchant').value = String(store.shop)
            $('price').focus()
          },
          details: openOffers,
        },
        shop === selected,
      ),
    )
  }
  if (others.childElementCount) panel.append(others)
  const remaining = decision.missing.filter(
    (m) =>
      !decision.shops.some(
        (s) => m.startsWith(s.name + ' · ') || s.offers.some((v) => m.startsWith(v.title + '：')),
      ),
  )
  if (remaining.length) notice(remaining.join('，'))
  const send = button('反馈问题', () => {
    show('detailTitle', '反馈试算问题')
    const feedback = decision
    show(
      'content',
      box(
        'feedback-choice',
        ...Object.entries({ terms: '条款有误', amount: '金额有误', missing: '缺少信息' }).map(
          ([key, text]) => {
            const b = button(
              text,
              () =>
                busy(
                  b,
                  async () => {
                    const peers = $('content').querySelectorAll('button')
                    peers.forEach((p) => (p.disabled = true))
                    try {
                      await api(
                        '/claim/decision/' + feedback.id + '/feedback?kind=' + key,
                        {},
                        'feedback',
                      )
                    } finally {
                      peers.forEach((p) => (p.disabled = false))
                    }
                    feedback.sent = true
                    if (feedback !== decision) return
                    $('details').close()
                    send.textContent = '已反馈，等待复核'
                    send.disabled = true
                  },
                  (e) => show('content', e.message),
                ),
              'plain',
            )
            return b
          },
        ),
      ),
    )
    open('details')
  })
  if (decision.id)
    panel.append(
      box(
        'tools',
        el('small', '仅供试算，领券不会自动支付。', 'simulation'),
        decision.sent ? el('small', '已反馈，等待复核') : send,
      ),
    )
}
function openOffers(shop, showTerms) {
  const ref = revision
  if (selection) invalidatePreview()
  lastChoice = document.activeElement
  show('detailTitle', shop.name + ' · ' + (showTerms ? '适用条款' : '选择优惠券'))
  offers(shop, showTerms, preview)
  const explain = button('核对条款依据', () =>
    busy(
      explain,
      async () => {
        const r = await api('/claim/explain', originalQuery, 'explain')
        if (ref !== revision || !$('details').open) return
        const match = r.shops?.find((s) => s.shop === shop.shop)
        const candidate = r.shops
          ?.filter((s) => !s.review)
          .flatMap((s) => s.offers)
          .find((v) => v.citations?.length >= 2 && v.status !== 'unknown')
        const same =
          match &&
          !match.review &&
          candidate &&
          match.offers.includes(candidate) &&
          shop.offers.some(
            (v) =>
              v.vid === candidate.vid &&
              v.version === candidate.version &&
              v.citations.some((d) => d.fragment === r.suggested_fragment),
          )
        if (same) offers(shop, true, preview, { vid: candidate.vid, fragment: r.suggested_fragment })
        explain.textContent = r.degraded || (same ? '已标出建议核对的原文' : '请以已核实的条款为准')
        $('content').prepend(explain)
      },
      (e) => (explain.textContent = e.message),
    ),
  )
  if (showTerms && shop.offers.some((v) => v.citations.length >= 2)) $('content').prepend(explain)
  open('details')
  $('content').scrollTop = 0
}
$('details').addEventListener('close', () => cancel('explain'))
let attempt = 0
function lockClaim(value) {
  $('finder').inert = value
  $('result').inert = value
  $('mine').disabled = value
  $('account').disabled = value
}
function invalidatePreview() {
  if (selection?.sending) lockClaim(false)
  attempt++
  clearInterval(timer)
  cancel('preview')
  selection = null
  if ($('sheet').open) $('sheet').close()
  $('dock').hidden = true
  show('dock')
  show('sheet')
}
function closePreview() {
  invalidatePreview()
  lastChoice?.focus({ preventScroll: true })
}
$('sheet').oncancel = (e) => {
  e.preventDefault()
  if (!selection?.sending) closePreview()
}
document.addEventListener('keydown', (e) => {
  if (
    e.key === 'Escape' &&
    !$('dock').hidden &&
    !document.querySelector('dialog[open]') &&
    !selection?.sending
  )
    closePreview()
})
function previewHost() {
  if (!selection) return
  const panel = selection.panel
  if (mobile.matches) {
    show('sheet', panel)
    $('dock').hidden = true
    open('sheet')
  } else {
    if ($('sheet').open) $('sheet').close()
    $('dock').hidden = false
    show('dock', panel)
  }
}
mobile.addEventListener('change', previewHost)

async function preview(shop, offer) {
  if (!offer.claimable || shop.review || selection?.sending) return
  invalidatePreview()
  const id = attempt
  const started = Date.now()
  const panel = box('preview')
  const close = button('×', closePreview, 'close')
  close.setAttribute('aria-label', '关闭预览')
  const body = box('preview-body', el('p', '正在核对领取资格…'))
  const actions = box('preview-actions')
  panel.append(box('bar', el('h2', '领取预览'), close), body, actions)
  $('details').close()
  selection = { panel, sending: false }
  previewHost()
  close.focus({ preventScroll: true })
  if (!mobile.matches && $('dock').getBoundingClientRect().top > innerHeight * 0.6)
    $('dock').scrollIntoView({ block: 'start' })
  try {
    const data = await api('/claim/preview/' + offer.vid, undefined, 'preview')
    if (id !== attempt) return
    const { voucher: v, quote, version } = data
    if (
      v.id !== offer.vid ||
      v.shop_id !== shop.shop ||
      (offer.version != null && version !== offer.version)
    ) {
      throw Object.assign(Error('门店或规则已变更，请修改条件后重新试算。'), { status: 409 })
    }
    if (shop.amount_source === '已发布套餐价' && quote.price != null && shop.amount !== quote.price)
      throw new Error('套餐价格已变更，请重新试算。')
    const value = el('strong')
    if (quote.rule?.kind === 'discount') value.textContent = String(quote.rule.value / 1000) + ' 折'
    else value.append(el('span', '¥'), String(v.actual_value / 100))
    const art = icon(
      decision.slots.category === '火锅' ||
        shop.offers.some((item) => item.citations?.some((d) => d.body.includes('火锅')))
        ? 'copper'
        : 'walletIcon',
    )
    const ticket = box(
      'ticket',
      box('', value, el('h3', v.title), el('small', shop.name + ' · 券 ' + v.id)),
      art,
    )
    const fees = line('领取费用', money(v.pay_value))
    const rules = el('details')
    rules.append(el('summary', '规则版本 ' + (version || '待核实') + ' · 领取条款'))
    if (quote.price != null) rules.append(el('p', '当前套餐价 ' + money(quote.price)))
    for (const d of quote.clauses || []) rules.append(el('p', d.source + ' · ' + d.body))
    const remaining = el('span', '', 'remaining')
    const notification = el('p', '', 'warning')
    notification.setAttribute('role', 'status')
    const confirm = button(
      '确认领取',
      async () => {
        if (selection?.sending || id !== attempt || confirm.disabled) return
        if (!tick()) return
        const state = selection
        state.sending = true
        lockClaim(true)
        clearInterval(timer)
        confirm.disabled = true
        confirm.textContent = '正在确认…'
        cancelButton.disabled = true
        close.disabled = true
        const account = token
        try {
          const r = await api('/claim/confirm', { ticket: data.ticket, decision: 'confirm' }, 'confirm')
          if (account !== token) return
          const msg = r.created ? '领取成功，已加入我的券。' : '这张券已领取，已找回原订单。'
          invalidatePreview()
          if (decision) {
            for (const store of decision.shops)
              for (const item of store.offers)
                if (item.vid === offer.vid) {
                  item.owned = true
                  item.claimable = false
                }
            draw()
          }
          notice()
          openOrders(msg)
        } catch (e) {
          if (e.name === 'AbortError' || id !== attempt) return
          state.sending = false
          lockClaim(false)
          close.disabled = cancelButton.disabled = false
          remaining.replaceChildren()
          if (e.status && e.status < 500) {
            notification.textContent = e.message
            actions.replaceChildren(
              button('重新预览', () => preview(shop, offer), 'primary'),
              cancelButton,
            )
          } else {
            notification.textContent = '领取结果暂未确认，请先查单。'
            actions.replaceChildren(
              button(
                '查看本人订单',
                () => {
                  closePreview()
                  openOrders()
                },
                'primary',
              ),
              cancelButton,
            )
          }
        }
      },
      'primary',
    )
    const cancelButton = button('取消', closePreview)
    function tick() {
      const left = Math.floor((started + 120000 - Date.now()) / 1000)
      if (left <= 0) {
        clearInterval(timer)
        remaining.textContent = '预览已过期，请重新核对。'
        confirm.disabled = true
        actions.replaceChildren(
          button('重新预览', () => preview(shop, offer), 'primary'),
          cancelButton,
        )
        return false
      }
      remaining.replaceChildren(icon('clock'), '预览剩余 ' + left + ' 秒')
      return true
    }
    body.replaceChildren(
      ticket,
      fees,
      rules,
      remaining,
      el('p', '本次只领取这张券，不会自动支付或核销。', 'note'),
      notification,
    )
    panel.append(el('p', '优惠仅供试算，实际以门店结算为准。', 'foot'))
    actions.replaceChildren(confirm, cancelButton)
    if (tick()) timer = setInterval(tick, 1000)
  } catch (e) {
    if (id !== attempt || e.name === 'AbortError') return
    body.replaceChildren(el('p', e.message, 'warning'))
    actions.replaceChildren(
      button(
        '重新试算',
        () => {
          closePreview()
          run()
        },
        'plain',
      ),
    )
  }
}
$('orders').addEventListener('close', () => {
  for (const k of ['mine', 'flash', 'lookup']) cancel(k)
  show('lookupStatus')
  $('lookup').reset()
})
function openOrders(msg = '') {
  if (!token) return requestLogin(() => openOrders())
  if (selection?.sending) return
  invalidatePreview()
  open('orders')
  show('orderStatus', msg)
  show('wallet', '正在查券…')
  show('flash', '正在查单…')
  void claims()
  void flashOrders()
}
$('mine').onclick = () => openOrders()
$('confirmUse').oncancel = (e) => {
  if (active.has('use')) e.preventDefault()
}
async function claims() {
  try {
    const rows = await api('/claim/mine', undefined, 'mine')
    show(
      'wallet',
      ...rows.map((r) => {
        const row = el('article')
        const expired =
          r.ends_at &&
          Date.parse(/Z|[+-]\d\d:\d\d$/.test(r.ends_at) ? r.ends_at : r.ends_at + 'Z') <= Date.now()
        row.append(
          el('strong', r.title + ' · ' + (r.used_at ? '已核销' : expired ? '已过期' : '已领取')),
          el('small', '券 ' + r.voucher_id + ' · 版本 ' + (r.policy_version || '待核实')),
          el('small', '订单 ' + r.id),
        )
        if (!r.used_at && !expired) {
          const use = button(
            '申请本人核销',
            () => {
              show('useText', r.title + ' · 券 ' + r.voucher_id)
              show('useStatus')
              $('redeem').onclick = () =>
                busy(
                  $('redeem'),
                  async () => {
                    $('confirmUse').querySelector('.close').disabled = true
                    try {
                      await api('/claim/use/' + r.id, {}, 'use')
                    } finally {
                      $('confirmUse').querySelector('.close').disabled = false
                    }
                    $('confirmUse').close()
                    show('orderStatus', '核销已完成。')
                    await claims()
                    if (decision) edit()
                  },
                  (err) => show('useStatus', err.status ? err.message : '暂未确认核销结果，请重新查单。'),
                )
              open('confirmUse')
            },
            'plain',
          )
          row.append(use)
        }
        return row
      }),
    )
    if (!rows.length) show('wallet', '暂无领取记录。')
  } catch (e) {
    if (e.name !== 'AbortError') show('wallet', e.message, button('重试', claims))
  }
}
function orderLine(o) {
  return box(
    'order-detail',
    el('strong', (o.title || '秒杀单') + ' · ' + (statusText[o.status] || '待核实')),
    el('small', o.order),
  )
}
async function flashOrders(cursor) {
  const panel = $('flash')
  panel.querySelector('button')?.remove()
  try {
    const r = await api(
      '/voucher-order/mine' + (cursor ? '?before=' + encodeURIComponent(cursor) : ''),
      undefined,
      'flash',
    )
    if (!cursor) panel.replaceChildren()
    panel.append(...r.items.map(orderLine))
    if (!panel.childNodes.length) panel.append('暂无秒杀订单。')
    if (r.next) panel.append(button('加载更多', () => flashOrders(r.next)))
  } catch (e) {
    if (e.name === 'AbortError') return
    if (!cursor) panel.replaceChildren()
    panel.append(button(e.message + ' · 重试', () => flashOrders(cursor)))
  }
}
$('lookup').onsubmit = (e) => {
  e.preventDefault()
  const key = $('orderKey').value.trim()
  const path = /^[0-9a-f]{32}$/.test(key) ? key : /^[1-9]\d{0,17}$/.test(key) ? 'by-voucher/' + key : null
  if (!path) return show('lookupStatus', '请核对订单号或数字券号。')
  void busy(
    e.submitter || $('lookup').querySelector('button'),
    async () => {
      const data = await api('/voucher-order/' + path, undefined, 'lookup')
      show('lookupStatus', orderLine(data))
    },
    (err) => show('lookupStatus', err.message),
  )
}
