<template>
  <button class="button"><slot /></button>
</template>

<style scoped>
.button {
  height: 40px;
  border-radius: 6px;
  border: 1px solid var(--border);
}
.button:focus-visible {
  outline: 2px solid var(--ring);
}
</style>
