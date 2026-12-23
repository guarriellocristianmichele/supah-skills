<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ name: string; size: string }>();
const subtitle = computed(() => `${props.name} · ${props.size}`);
const label = computed(() => props.name + " · " + props.size);
</script>

<template>
  <p>{{ subtitle }}</p>
  <p>{{ [name, size].join(" · ") }}</p>
  <p>{{ `${name} · ${size}` }}</p>
</template>
