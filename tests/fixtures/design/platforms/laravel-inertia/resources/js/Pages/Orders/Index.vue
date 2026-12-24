<script>
import AppLayout from '@/Layouts/AppLayout.vue'

export default { layout: AppLayout }
</script>
<script setup>
import OrderRow from '@/Components/OrderRow.vue'
</script>
<template><h1>Orders</h1><ul><OrderRow>1</OrderRow></ul></template>
