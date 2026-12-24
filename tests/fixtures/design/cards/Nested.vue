<template>
  <main>
    <Card>
      <p>Plan</p>
      <div :class="['rounded-md border p-4', late && 'opacity-50']"><b>{{ seats }}</b> seats</div>
    </Card>
    <section class="panel">
      <v-card>{{ address }}</v-card>
    </section>
  </main>
</template>

<style scoped>
.panel { border-radius: 12px; box-shadow: 0 1px 2px rgb(0 0 0 / 0.1); padding: 24px; }
</style>
