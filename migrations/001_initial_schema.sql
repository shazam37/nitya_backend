-- Nitya — Initial Database Schema
-- Run this in your Supabase SQL Editor (Dashboard → SQL Editor → New Query)
-- All tables use UUID primary keys. RLS is enabled on all tables.

-- ─── Enable Extensions ────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- gen_random_uuid(), encryption

-- ─── Users ────────────────────────────────────────────────────────────────────
-- Supabase Auth manages auth.users. This table extends it with app-specific fields.
CREATE TABLE public.users (
    id              UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email           VARCHAR(255) NOT NULL,
    phone           VARCHAR(20),
    display_name    VARCHAR(100),
    subscription_tier       VARCHAR(20)     DEFAULT 'free',   -- free | pro | lifetime
    subscription_expires_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ     DEFAULT NOW(),
    last_active_at  TIMESTAMPTZ     DEFAULT NOW()
);

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
CREATE POLICY "users: own row only" ON public.users
    USING (auth.uid() = id);

-- Auto-create user row when Supabase Auth user signs up
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.users (id, email)
    VALUES (NEW.id, NEW.email)
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();


-- ─── User Wiki ────────────────────────────────────────────────────────────────
CREATE TABLE public.user_wiki (
    user_id         UUID PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
    version         INTEGER         DEFAULT 1,
    profile         JSONB           DEFAULT '{}'::jsonb,
    last_updated_at TIMESTAMPTZ     DEFAULT NOW(),
    last_updated_by VARCHAR(20)     DEFAULT 'system'  -- user | agent | system
);

ALTER TABLE public.user_wiki ENABLE ROW LEVEL SECURITY;
CREATE POLICY "user_wiki: own row only" ON public.user_wiki
    USING (auth.uid() = user_id);

CREATE INDEX idx_user_wiki_user ON public.user_wiki(user_id);


-- ─── Wiki Change Log ──────────────────────────────────────────────────────────
-- Every change the agent makes to the wiki is logged here for auditability.
CREATE TABLE public.wiki_change_log (
    id              UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID            NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    changed_by      VARCHAR(20),    -- agent | user
    section         VARCHAR(50),
    field_path      VARCHAR(100),
    old_value       JSONB,
    new_value       JSONB,
    confidence      FLOAT,
    source          VARCHAR(30),    -- user_stated | document_analysis | agent_inferred
    reason          TEXT,
    conversation_id UUID,
    created_at      TIMESTAMPTZ     DEFAULT NOW()
);

ALTER TABLE public.wiki_change_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY "wiki_change_log: own rows only" ON public.wiki_change_log
    USING (auth.uid() = user_id);

CREATE INDEX idx_wiki_change_log_user ON public.wiki_change_log(user_id);
CREATE INDEX idx_wiki_change_log_created ON public.wiki_change_log(created_at DESC);


-- ─── User Facts ───────────────────────────────────────────────────────────────
-- Discrete learnable facts that don't fit the structured wiki fields.
CREATE TABLE public.user_facts (
    id                  UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID        NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    category            VARCHAR(50),
    fact_key            VARCHAR(100),
    fact_value          TEXT,
    confidence          FLOAT,
    source              VARCHAR(30),
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    last_confirmed_at   TIMESTAMPTZ DEFAULT NOW(),
    is_active           BOOLEAN     DEFAULT true
);

ALTER TABLE public.user_facts ENABLE ROW LEVEL SECURITY;
CREATE POLICY "user_facts: own rows only" ON public.user_facts
    USING (auth.uid() = user_id);

CREATE INDEX idx_user_facts_user ON public.user_facts(user_id, category);
CREATE INDEX idx_user_facts_active ON public.user_facts(user_id, is_active);


-- ─── Conversations ────────────────────────────────────────────────────────────
CREATE TABLE public.conversations (
    id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID        NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    section         VARCHAR(50) DEFAULT 'wiki_chat',
    title           VARCHAR(200),
    started_at      TIMESTAMPTZ DEFAULT NOW(),
    last_message_at TIMESTAMPTZ,
    is_active       BOOLEAN     DEFAULT true
);

ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY "conversations: own rows only" ON public.conversations
    USING (auth.uid() = user_id);

CREATE INDEX idx_conversations_user ON public.conversations(user_id, is_active);
CREATE INDEX idx_conversations_last_message ON public.conversations(last_message_at DESC);


-- ─── Messages ─────────────────────────────────────────────────────────────────
CREATE TABLE public.messages (
    id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID        NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    role            VARCHAR(20) NOT NULL,   -- user | assistant | tool
    content         TEXT        NOT NULL,
    tool_calls      JSONB,
    tool_results    JSONB,
    tokens_used     INTEGER     DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Messages inherit user isolation through conversations — direct RLS not needed
-- but we add it for defence in depth
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY "messages: own conversations only" ON public.messages
    USING (
        conversation_id IN (
            SELECT id FROM public.conversations WHERE user_id = auth.uid()
        )
    );

CREATE INDEX idx_messages_conversation ON public.messages(conversation_id, created_at);


-- ─── Documents ────────────────────────────────────────────────────────────────
CREATE TABLE public.documents (
    id                  UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID        NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    conversation_id     UUID        REFERENCES public.conversations(id),
    document_type       VARCHAR(50),    -- payslip | lab_report | rent_agreement | offer_letter | etc.
    storage_path        TEXT,           -- Supabase Storage path
    original_filename   VARCHAR(255),
    analysis_result     JSONB,
    delete_after        TIMESTAMPTZ,    -- scheduled auto-deletion
    created_at          TIMESTAMPTZ     DEFAULT NOW()
);

ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY "documents: own rows only" ON public.documents
    USING (auth.uid() = user_id);

CREATE INDEX idx_documents_user ON public.documents(user_id);
CREATE INDEX idx_documents_delete ON public.documents(delete_after);


-- ─── Schemes Database ─────────────────────────────────────────────────────────
-- Government scheme records — populated by seed scripts, not user-generated.
CREATE TABLE public.schemes (
    id                      UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    name                    VARCHAR(200) NOT NULL,
    description             TEXT,
    category                VARCHAR(50),    -- housing | agriculture | employment | health | etc.
    level                   VARCHAR(20),    -- central | state
    state                   VARCHAR(50),    -- NULL for central schemes
    eligibility_criteria    JSONB,          -- structured criteria for matcher
    benefits                TEXT,
    application_url         TEXT,
    document_requirements   JSONB,
    is_active               BOOLEAN     DEFAULT true,
    last_updated            TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_schemes_category ON public.schemes(category, is_active);
CREATE INDEX idx_schemes_state ON public.schemes(state, is_active);


-- ─── Payments ─────────────────────────────────────────────────────────────────
CREATE TABLE public.payments (
    id                      UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID        NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    razorpay_order_id       VARCHAR(100),
    razorpay_payment_id     VARCHAR(100),
    amount                  INTEGER,    -- in paise
    currency                VARCHAR(5)  DEFAULT 'INR',
    plan                    VARCHAR(30),    -- pro_monthly | pro_annual | lifetime
    status                  VARCHAR(20) DEFAULT 'created',  -- created | paid | failed
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
CREATE POLICY "payments: own rows only" ON public.payments
    USING (auth.uid() = user_id);

CREATE INDEX idx_payments_user ON public.payments(user_id);
CREATE INDEX idx_payments_order ON public.payments(razorpay_order_id);


-- ─── Usage Log ────────────────────────────────────────────────────────────────
-- Track usage for free tier enforcement.
CREATE TABLE public.usage_log (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID        NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    action_type VARCHAR(50),    -- chat_message | document_analysis | scheme_search
    section     VARCHAR(50),
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.usage_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY "usage_log: own rows only" ON public.usage_log
    USING (auth.uid() = user_id);

CREATE INDEX idx_usage_log_user_month ON public.usage_log(user_id, created_at);


-- ─── Supabase Storage Bucket ──────────────────────────────────────────────────
-- Run separately in Supabase Dashboard → Storage → Create bucket: "documents"
-- Or via Supabase CLI:
--   supabase storage create documents --public=false
-- Policy: users can only read/write their own files (path starts with their user_id)

-- ─── Helpful Views ────────────────────────────────────────────────────────────

CREATE VIEW public.user_monthly_usage AS
SELECT
    user_id,
    action_type,
    COUNT(*) as count,
    DATE_TRUNC('month', created_at) as month
FROM public.usage_log
GROUP BY user_id, action_type, DATE_TRUNC('month', created_at);
