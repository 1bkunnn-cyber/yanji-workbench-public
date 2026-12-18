<script setup lang="ts">
import {onMounted,ref} from 'vue'
defineProps<{title:string;busy:boolean}>()
const emit=defineEmits<{close:[]}>()
const dialog=ref<HTMLDialogElement>()
onMounted(()=>dialog.value?.showModal())
</script>
<template>
<dialog ref="dialog" aria-labelledby="modal-title" @cancel.prevent="!busy && emit('close')">
  <header><h2 id="modal-title">{{title}}</h2><button :disabled="busy" @click="emit('close')" aria-label="关闭">关闭</button></header>
  <section class="modal-body"><slot/></section>
  <footer><slot name="actions"/></footer>
</dialog>
</template>
