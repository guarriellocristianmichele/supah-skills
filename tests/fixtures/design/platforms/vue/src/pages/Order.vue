<script setup lang="ts">
import Badge from '../components/Badge.vue'
import router from '../router'
</script>
<template><Badge /><button @click="router.push('/orders')">All orders</button></template>
