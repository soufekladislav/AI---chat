=== Fresh Advisor ===
Requires at least: 6.2
Requires PHP: 7.4
Stable tag: 0.2.16

Pilot for explicitly approved HTTPS sites. Install and activate, create a pairing code in Fresh Chat superadmin, enter site ID, code and dedicated Engine customer API key. Configure branding, selected public source IDs and enable. The WordPress account is used directly, guests have first-party opaque cookies and temporary histories. Explicit guest history import after authenticating on the site; no automated account creation, paid features, attachments or voice in this pilot. PHP mbstring is required. Do not select private/Premium posts. No WordPress data sent until the visitor sends a message except connection metadata. Data retention and privacy policy must be configured by site operator; Engine may retain previews. Dedicated Engine key; update requires official manifest and checksum. See docs/fresh-advisor-v2.md in Fresh Chat repository.

Use [fresh_advisor_button] in content or Elementor Shortcode widget to open the existing Advisor panel. The separate HTML shortcode button setting uses the same restricted inline markup as the floating launcher. Optional label attribute sets accessible label and default text. No automatic AI request. Requires enabled, paired Advisor.

Article listen: local public post cards can open the actual post in the same tab and reopen the Advisor. Fresh Voice reads the visible article text locally; browser autoplay restrictions may require pressing the play control again. Mobile can switch between the article and full chat. External or protected articles are not read.

0.2.16: distinguish temporary Fresh Chat outages from actual authorization denial; verified WordPress history is not revoked due to an upstream 5xx.
