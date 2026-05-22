# Step 32 — Legal Disclaimer and Persistent Footer

## Goal
Add a legal disclaimer modal shown on first run (must acknowledge before proceeding). Add a persistent footer on every answer screen. Add disclaimer text to the system prompt and copy-prompt output.

## Prerequisites
- Step 31 complete (first-run experience working)

## Instructions

### 1. Add disclaimer acceptance to onboarding flow

In `Onboarding.tsx`, update the welcome phase to require acknowledgment before proceeding:

```tsx
const [accepted, setAccepted] = useState(false)

// Replace the "Get started" button section with:
<div className="space-y-3 pt-4">
  <label className="flex items-start gap-3 cursor-pointer">
    <input
      type="checkbox"
      checked={accepted}
      onChange={e => setAccepted(e.target.checked)}
      className="mt-0.5 shrink-0"
    />
    <span className="text-xs text-gray-300">
      I understand that Right provides general legal <strong>information</strong>, not legal <strong>advice</strong>,
      and that nothing in this app creates an attorney-client relationship. For urgent situations or
      complex legal matters, I will consult a qualified attorney or legal services organization.
    </span>
  </label>

  <button
    onClick={startPreparing}
    disabled={!accepted || sidecarStatus !== 'healthy'}
    className="w-full py-3 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
  >
    I understand — Get started →
  </button>
</div>
```

### 2. Persistent footer on Chat screen

The Chat screen already has a disclaimer line. Make it more prominent and permanent:

```tsx
// In Chat.tsx, replace the single-line disclaimer with:
<footer className="px-6 py-3 border-t bg-gray-50 flex items-center justify-between">
  <p className="text-xs text-gray-400">
    General legal information only — not legal advice. Nothing here creates an attorney-client relationship.
  </p>
  <div className="flex gap-3 text-xs text-gray-400 shrink-0">
    <span>Legal Services NYC: 917-661-4500</span>
    <span>·</span>
    <button
      onClick={() => window.api.invoke('shell:open-url', { url: 'https://lawhelpny.org' })}
      className="text-blue-500 hover:underline"
    >
      LawHelpNY ↗
    </button>
  </div>
</footer>
```

### 3. Disclaimer in every LLM response

Update `prompt_builder.py` SYSTEM_PROMPT to enforce disclaimer placement:

```python
SYSTEM_PROMPT = """You are a legal information assistant for NYC tenants...

CRITICAL: End every response with this exact line:
---
*This is general legal information, not legal advice. For urgent matters, contact Legal Services NYC at 917-661-4500 or visit lawhelpny.org.*"""
```

And in the copy-prompt output: the assembled prompt already includes the system prompt, so the disclaimer instruction is always present.

### 4. Add disclaimer strip to every assistant message in the UI

After the `SourcesPanel` and before the `CopyPromptButton`, always show:

```tsx
<p className="mt-2 text-xs text-gray-400 italic">
  General legal information, not legal advice.
</p>
```

### 5. Add "About" section to Settings with full disclaimer text

In `Settings.tsx`, add at the bottom:

```tsx
<section>
  <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">About</h2>
  <div className="bg-gray-50 border rounded-lg p-4 text-xs text-gray-600 space-y-2">
    <p><strong>Right — NYC Tenant Rights Assistant</strong></p>
    <p>
      This application provides general legal information about New York City and New York State
      tenant rights. It is not a substitute for legal advice from a licensed attorney.
    </p>
    <p>
      Nothing in this application creates an attorney-client relationship. The information may
      not reflect the most recent changes in law. Laws and regulations change frequently.
    </p>
    <p>
      For free legal help: <strong>Legal Services NYC</strong> (917-661-4500) ·{' '}
      <strong>NYLAG</strong> (nylag.org) · <strong>Legal Aid Society</strong> (212-577-3300) ·{' '}
      <strong>LawHelpNY</strong> (lawhelpny.org)
    </p>
  </div>
</section>
```

### 6. Ensure disclaimer appears in copy-prompt text

In `prompt_builder.py`, add a footer to every assembled prompt:

```python
DISCLAIMER_FOOTER = (
    "\n\n---\n"
    "IMPORTANT: This information is provided for general educational purposes only and does not "
    "constitute legal advice. Nothing here creates an attorney-client relationship. Laws change "
    "frequently. For legal advice, consult a licensed New York attorney or contact:\n"
    "• Legal Services NYC: 917-661-4500\n"
    "• LawHelpNY: lawhelpny.org\n"
    "• NYLAG: nylag.org"
)

# Append to full_prompt at end of assemble_prompt():
full_prompt = "".join(prompt_parts) + DISCLAIMER_FOOTER
```

## Verify Before Moving On

- [ ] Onboarding checkbox must be checked before "Get started" is enabled
- [ ] Every Chat response has "General legal information, not legal advice." below it
- [ ] Chat footer always shows Legal Services NYC phone number
- [ ] Copy-prompt output includes the disclaimer footer at the end
- [ ] LLM responses (BYOK mode) include the disclaimer line (system prompt enforces it)
- [ ] Settings About section shows full disclaimer text
- [ ] Clicking "LawHelpNY ↗" opens the correct URL in system browser

## Next Step
→ `33-distribution-packaging.md`
