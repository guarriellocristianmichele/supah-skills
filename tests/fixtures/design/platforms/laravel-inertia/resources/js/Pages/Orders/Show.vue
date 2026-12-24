<script setup>
import { Link } from '@inertiajs/vue3'
import StatusBadge from '@/Components/StatusBadge.vue'
import OrderLines from './Partials/OrderLines.vue'
</script>
<template><h1>Order</h1><StatusBadge /><OrderLines /><Link href="/orders">Orders</Link></template>
