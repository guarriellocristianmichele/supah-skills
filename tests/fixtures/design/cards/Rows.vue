<template>
  <main>
    <v-card v-for="order in orders" :key="order.id">
      <h3>{{ order.number }}</h3>
      <p>{{ order.customer }}</p>
      <p>{{ order.total }}</p>
    </v-card>
    <template v-for="(user, i) of users" :key="user.id">
      <div class="user">
        <b>{{ user.name }}</b> {{ user.role }} <time>{{ user.lastSeen }}</time>
      </div>
    </template>
  </main>
</template>

<style scoped>
.user { border-radius: 8px; border: 1px solid #ddd; padding: 1rem; }
</style>
