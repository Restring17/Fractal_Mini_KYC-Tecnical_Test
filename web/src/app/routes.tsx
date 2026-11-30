import type { RouteObject } from 'react-router'

import { FaqAssistant } from '../features/faq-chat/FaqAssistant'
import { OnboardingPage } from '../features/onboarding/OnboardingPage'
import { OperatorPage } from '../features/operator/OperatorPage'
import { Layout } from './Layout'
import { NotFoundPage } from './NotFoundPage'

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      {
        index: true,
        element: (
          <>
            <OnboardingPage />
            <FaqAssistant />
          </>
        ),
      },
      { path: 'operator', element: <OperatorPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
