import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import PhotoEvidenceView from '@/views/PhotoEvidenceView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/photo_evidence', name: 'photo_evidence', component: PhotoEvidenceView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
