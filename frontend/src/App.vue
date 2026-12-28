<script setup lang="ts">
import BackendStatus from '@/components/BackendStatus.vue'
</script>

<template>
  <main class="app">
    <header>
      <h1>Radar de Red</h1>
      <p>Capacidad de la red eléctrica y proyectos detectados en boletines oficiales.</p>
    </header>
    <BackendStatus />
  </main>
</template>

<style>
body {
  margin: 0;
  font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
  color: #1f2328;
}
.app {
  padding: 1.5rem;
  max-width: 72rem;
  margin: 0 auto;
}
header p {
  color: #57606a;
}
</style>
