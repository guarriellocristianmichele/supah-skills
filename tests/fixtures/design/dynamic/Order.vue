<script setup lang="ts">
defineProps<{ item: { name: string; size: string; stock: number } }>();
</script>

<template>
  <section>
    <p>{{ item.name }} · {{ item.size }}</p>
    <p><b>{{ item.name }}</b> · {{ item.size }}</p>
    <p>{{ item.stock > 0 ? "yes" : "no" }} &#183; in stock</p>
    <p>{{ item.name }}<span>·</span>{{ item.size }}</p>
    <a href="/orders">{{ item.name }} →</a>
    <p>STATUS — {{ item.size }}</p>
    <h2>🚀 {{ item.name }}</h2>
  </section>
</template>
