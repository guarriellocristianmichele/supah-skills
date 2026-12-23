<script setup>
defineProps({ item: Object });
</script>

<template>
  <Card :subtitle="`${item.name} · ${item.size}`" />
  <p v-text="[item.name, item.size].join(' · ')" />
  <Card v-bind:title="item.name + ' · ' + item.size" />
  <span :title="`${item.name} · ${item.size}`" :aria-label="`${item.name} · ${item.size}`" :key="`${item.name}·${item.size}`">{{ item.name }}</span>
  <img :alt="item.name + ' · ' + item.size" :src="item.photo" :data-label="item.name + ' · ' + item.size">
  <BaseLayout :title="`${item.name} · Workshop`" />
  <Card subtitle="Red · Size M" @click="log.info(item.name + ' · ' + item.size)" />
</template>
