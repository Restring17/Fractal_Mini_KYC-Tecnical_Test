import type { RouteObject } from 'react-router'

import { OnboardingPage } from '../features/onboarding/OnboardingPage'
import { OperatorPage } from '../features/operator/OperatorPage'
import { Layout } from './Layout'
import { NotFoundPage } from './NotFoundPage'

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <OnboardingPage /> },
      { path: 'operator', element: <OperatorPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
