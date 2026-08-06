/* ══════════════════════════════════════════════════════════
   Ad unit initialiser.
   ──────────────────────────────────────────────────────────
   This runs ONLY on the static content pages (how-to-play,
   strategy, about).  It is deliberately not loaded on the
   game screen: AdSense prohibits ads that sit beside
   interactive controls or inside dialogs, and the board,
   the swap toggle and the result/promotion overlays are all
   exactly that.

   Each <ins> is only activated when it has a real numeric
   slot id.  Until you create the ad units in the AdSense
   dashboard and paste the ids in, the whole slot (including
   its "Advertisement" label) is removed from the page rather
   than left as an empty labelled gap.
   ══════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var AD_CLIENT = 'ca-pub-2643376398329095';

  function init() {
    var units = document.querySelectorAll('ins.adsbygoogle');
    for (var i = 0; i < units.length; i++) {
      var el = units[i];
      var slot = el.getAttribute('data-ad-slot') || '';
      var wrapper = el.parentNode;

      // Not configured yet — drop the reserved block entirely.
      if (!/^\d{6,}$/.test(slot)) {
        if (wrapper && wrapper.classList.contains('ad-slot')) {
          wrapper.parentNode.removeChild(wrapper);
        }
        continue;
      }

      el.setAttribute('data-ad-client', AD_CLIENT);
      try {
        (window.adsbygoogle = window.adsbygoogle || []).push({});
      } catch (e) {
        /* ad blocker or offline — nothing to do */
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
