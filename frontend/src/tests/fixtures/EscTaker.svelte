<!-- Rendered after the works layout: marks Esc handled from its own window listener -->
<svelte:window onkeydown={(e) => e.key === 'Escape' && e.preventDefault()} />
