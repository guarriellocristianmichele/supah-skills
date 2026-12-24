<template>
  <main>
    <Card>
      <template #header>Plan</template>
      <p class="chip">{{ seats }} seats</p>
      <textarea class="rounded-md border p-3" />
      <Teleport to="body">
        <div class="fixed inset-0">
          <div class="rounded-lg border bg-white p-6">{{ warning }}</div>
        </div>
      </Teleport>
    </Card>
    <Card v-if="late">Late</Card>
    <Card v-else>Paid</Card>
  </main>
</template>

<style scoped>
.chip { border-radius: 6px; border: 1px solid #ddd; padding: 2px 8px; }
</style>
