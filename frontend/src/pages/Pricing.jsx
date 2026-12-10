import React, { useEffect, useState } from 'react'
import { Check, Sparkles } from 'lucide-react'
import { AppShell } from '../components/layout/AppShell'
import { PageHeader } from '../components/ui/PageHeader'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { v1Api } from '../services/v1Api'
import { useToast } from '../contexts/ToastContext'

const FREE_FEATURES = [
  '1 active learning roadmap',
  'Full manual Kanban board & skill tracker',
  '2 JD skill gap analyses per month',
  'Basic JSON portfolio export',
]

const PRO_FEATURES = [
  'Unlimited active roadmaps & instant switching',
  'Unlimited JD skill gap analyses',
  'AI Diagnostic Quizzes & AI Code Reviews',
  '1-Click AI Auto-Scheduler & Adaptive Re-planning',
  'Shareable Public Proof-of-Work Portfolio (/u/:username)',
]

const Pricing = () => {
  const [plans, setPlans] = useState([])
  const [status, setStatus] = useState(null)
  const [busyCode, setBusyCode] = useState(null)
  const toast = useToast()

  useEffect(() => {
    Promise.all([v1Api.getPlans(), v1Api.getBillingStatus()])
      .then(([p, s]) => {
        setPlans(p)
        setStatus(s)
      })
      .catch(() => toast?.error?.('Could not load subscription plans'))
  }, [])

  const handleCheckout = async (planCode) => {
    setBusyCode(planCode)
    try {
      const key = `chk_${planCode}_${Date.now()}`
      const res = await v1Api.createCheckout(planCode, key)
      toast?.success?.(`Checkout initialized (${res.plan_code})`)
      if (res.checkout_url) {
        window.open(res.checkout_url, '_blank', 'noopener,noreferrer')
      }
    } catch {
      toast?.error?.('Failed to start checkout')
    } finally {
      setBusyCode(null)
    }
  }

  return (
    <AppShell>
      <div className="max-w-5xl mx-auto px-4 py-6">
        <PageHeader
          eyebrow="LEVELUP • SUBSCRIPTION"
          title="Free & Pro Plans"
          subtitle={
            status
              ? `Current plan: ${status.plan_name} • Gap analyses used this month: ${status.gap_analyses_used}${
                  status.monthly_gap_limit ? ` / ${status.monthly_gap_limit}` : ' (Unlimited)'
                }`
              : 'Choose the self-study tier that matches your pace.'
          }
        />

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {(plans.length
            ? plans
            : [
                { code: 'FREE', name: 'Free', price_cents: 0 },
                { code: 'PRO_MONTHLY', name: 'Pro Monthly', price_cents: 1200 },
                { code: 'PRO_ANNUAL', name: 'Pro Annual', price_cents: 9900 },
              ]
          ).map((plan) => {
            const isFree = plan.code === 'FREE'
            const isCurrent = status?.plan_code === plan.code
            const features = isFree ? FREE_FEATURES : PRO_FEATURES
            const priceText = isFree
              ? '$0'
              : plan.code === 'PRO_ANNUAL'
              ? `$${(plan.price_cents / 100).toFixed(0)}/yr`
              : `$${(plan.price_cents / 100).toFixed(0)}/mo`

            return (
              <Card key={plan.code} className={isCurrent ? 'border-orange-500 shadow-sm' : ''}>
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <CardTitle className="text-lg">{plan.name}</CardTitle>
                    {!isFree && <Sparkles className="w-4 h-4 text-orange-500" />}
                  </div>
                  <div className="text-3xl font-bold pt-2">{priceText}</div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ul className="space-y-2 text-sm text-muted-foreground">
                    {features.map((f) => (
                      <li key={f} className="flex items-start gap-2">
                        <Check className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                  <Button
                    className="w-full"
                    variant={isCurrent || isFree ? 'outline' : 'default'}
                    disabled={isCurrent || isFree || busyCode === plan.code}
                    onClick={() => handleCheckout(plan.code)}
                  >
                    {isCurrent ? 'Current Plan' : isFree ? 'Included' : busyCode === plan.code ? 'Starting...' : `Upgrade to ${plan.name}`}
                  </Button>
                </CardContent>
              </Card>
            )
          })}
        </div>
      </div>
    </AppShell>
  )
}

export default Pricing
