-- Lethexa Multi-Tenant Customer Onboarding, Subscriptions & RBAC Schema
-- Run as the PostgreSQL database owner (e.g. postgres) against lethexa_app:
--   psql -U postgres -d lethexa_app -f backend/migrations/006_orgs_subscriptions_rbac.sql

CREATE TABLE IF NOT EXISTS organizations (
    org_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(80) UNIQUE NOT NULL,
    domain VARCHAR(160) NOT NULL DEFAULT '',
    region VARCHAR(64) NOT NULL DEFAULT 'India (ap-south-1)',
    privacy_contact VARCHAR(255) NOT NULL DEFAULT '',
    plan_code VARCHAR(32) NOT NULL DEFAULT 'starter',
    subscription_status VARCHAR(32) NOT NULL DEFAULT 'trial',
    credits_allocated INTEGER NOT NULL DEFAULT 1000,
    credits_used INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS subscriptions (
    subscription_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    plan_code VARCHAR(32) NOT NULL,
    billing_cycle VARCHAR(16) NOT NULL DEFAULT 'monthly',
    price_inr INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    payment_ref VARCHAR(128) NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    renews_at TIMESTAMPTZ NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '30 days')
);

CREATE TABLE IF NOT EXISTS org_memberships (
    membership_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role VARCHAR(24) NOT NULL CHECK (role IN ('ADMIN', 'REVIEWER', 'OPERATOR', 'VIEWER')),
    invited_by VARCHAR(255) NOT NULL DEFAULT 'system',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_org_user UNIQUE (org_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_org ON subscriptions(org_id);
CREATE INDEX IF NOT EXISTS idx_org_memberships_org ON org_memberships(org_id);
CREATE INDEX IF NOT EXISTS idx_org_memberships_user ON org_memberships(user_id);
