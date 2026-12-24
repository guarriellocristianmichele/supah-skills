<script setup lang="ts">
const steps = ref<Step[]>([
  { title: "Pick a day" },
]);
</script>

<template>
  <main>
    <Card v-for="product in products" :key="product.id">
      <img :src="product.photo" :alt="product.name">
      <h3>{{ product.name }}</h3>
      <p>{{ product.price }}</p>
      <p>{{ product.stock }}</p>
    </Card>
    <Card v-for="step in steps" :key="step.title">{{ step.title }} {{ step.place }} {{ step.hour }}</Card>
    <Card v-for="user in users" :key="user.id">{{ user.name }} {{ $t('role') }} {{ user.role }}</Card>
    <Card>{{ order.number }} {{ order.customer }} {{ order.total }}</Card>
  </main>
</template>
