/* A scroll bar above every wide table as well as below it, on every Sage X3 screen (2 Dec, James: "scroll bars top
   and bottom to move across the columns / attributes - one, for example, is only at the bottom").
   Any box that scrolls sideways and holds a table gets a thin bar just above it; the two move together. The bar
   appears only while the table is wider than its box, and follows it as tables are redrawn, filtered or resized.
   Served by live_orders_routes.py at /api/live-orders/topscroll.js; each page loads it with one <script> tag. */
(function () {
  if (window.__sdiTopScroll) return;
  window.__sdiTopScroll = true;
  var BAR = 'sdi-topscroll', bars = new WeakMap(), busy = false, timer = 0;
  var css = document.createElement('style');
  // a definite grey thumb, so the bar shows even where the browser would otherwise fade scroll bars out
  css.textContent = '.' + BAR + '{overflow-x:auto;overflow-y:hidden;height:14px;margin:0 0 3px;max-width:100%}' +
    '.' + BAR + '>div{height:1px}' +
    '.' + BAR + '::-webkit-scrollbar{height:12px}' +
    '.' + BAR + '::-webkit-scrollbar-track{background:rgba(127,127,127,.12);border-radius:6px}' +
    '.' + BAR + '::-webkit-scrollbar-thumb{background:rgba(127,127,127,.6);border-radius:6px}' +
    '.' + BAR + '::-webkit-scrollbar-thumb:hover{background:rgba(127,127,127,.85)}';
  document.head.appendChild(css);

  function scrolls(el) {
    if (el.classList.contains(BAR) || !el.querySelector('table')) return false;
    var x = getComputedStyle(el).overflowX;
    return x === 'auto' || x === 'scroll';
  }
  function link(box) {
    var bar = document.createElement('div'), inner = document.createElement('div');
    bar.className = BAR;
    bar.setAttribute('aria-hidden', 'true');
    bar.appendChild(inner);
    box.parentNode.insertBefore(bar, box);
    // each follows the other only when they differ, so the echo of a move stops at once
    bar.addEventListener('scroll', function () { if (Math.abs(box.scrollLeft - bar.scrollLeft) > 1) box.scrollLeft = bar.scrollLeft; });
    box.addEventListener('scroll', function () { if (Math.abs(bar.scrollLeft - box.scrollLeft) > 1) bar.scrollLeft = box.scrollLeft; });
    var b = { bar: bar, inner: inner };
    bars.set(box, b);
    return b;
  }
  function update() {
    timer = 0;
    busy = true;
    try {
      var boxes = document.querySelectorAll('div,section');
      for (var i = 0; i < boxes.length; i++) {
        var box = boxes[i];
        if (!scrolls(box)) continue;
        var wide = box.scrollWidth > box.clientWidth + 1 && box.offsetParent !== null;
        var b = bars.get(box);
        if (!b) {
          if (!wide) continue;
          b = link(box);
        }
        if (b.bar.parentNode !== box.parentNode || b.bar.nextSibling !== box) box.parentNode.insertBefore(b.bar, box);
        b.bar.style.display = wide ? '' : 'none';
        if (!wide) continue;
        var w = box.scrollWidth + 'px', bw = box.clientWidth + 'px';
        if (b.inner.style.width !== w) b.inner.style.width = w;
        if (b.bar.style.width !== bw) b.bar.style.width = bw;
        if (Math.abs(b.bar.scrollLeft - box.scrollLeft) > 1) b.bar.scrollLeft = box.scrollLeft;
      }
    } finally {
      busy = false;
    }
  }
  function soon() { if (!busy && !timer) timer = setTimeout(update, 150); }
  new MutationObserver(soon).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener('resize', soon);
  document.addEventListener('click', soon, true);           // tabs and filters that only show / hide
  document.addEventListener('input', soon, true);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', soon); else soon();
})();
