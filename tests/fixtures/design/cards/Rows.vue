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
    <router-link v-for="order in orders" :key="order.id" :to="order.url" class="flex rounded-lg border p-4">
      <span>{{ order.number }}</span> <span>{{ order.customer }}</span> <span>{{ order.total }}</span>
    </router-link>
  </main>
</template>

<style scoped>
.user { border-radius: 8px; border: 1px solid #ddd; padding: 1rem; }
</style>
