-- AI Merchandiser BD — PostgreSQL schema (also works with SQLite for dev)
CREATE TABLE IF NOT EXISTS organizations (
  id SERIAL PRIMARY KEY,
  name VARCHAR NOT NULL,
  type VARCHAR DEFAULT 'factory',
  created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY,
  email VARCHAR UNIQUE NOT NULL,
  hashed_password VARCHAR NOT NULL,
  full_name VARCHAR,
  role VARCHAR DEFAULT 'individual',
  organization_id INTEGER REFERENCES organizations(id),
  is_active BOOLEAN DEFAULT TRUE,
  locale VARCHAR DEFAULT 'en',
  created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS products (
  id SERIAL PRIMARY KEY,
  name VARCHAR NOT NULL,
  garment_type VARCHAR,
  description TEXT,
  status VARCHAR DEFAULT 'draft',
  revision INTEGER DEFAULT 1,
  owner_id INTEGER NOT NULL REFERENCES users(id),
  organization_id INTEGER REFERENCES organizations(id),
  ai_analysis JSONB,
  techpack JSONB,  -- structured cutting / sewing / materials pack
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS measurements (
  id SERIAL PRIMARY KEY,
  product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  point_of_measure VARCHAR NOT NULL,
  size VARCHAR,
  value_cm FLOAT,
  tolerance_cm FLOAT,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS bom_items (
  id SERIAL PRIMARY KEY,
  product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  item_type VARCHAR NOT NULL,
  name VARCHAR NOT NULL,
  specification TEXT,
  quantity_per_unit FLOAT,
  unit VARCHAR
);
CREATE TABLE IF NOT EXISTS documents (
  id SERIAL PRIMARY KEY,
  product_id INTEGER REFERENCES products(id) ON DELETE CASCADE,
  owner_id INTEGER NOT NULL REFERENCES users(id),
  doc_type VARCHAR NOT NULL,
  title VARCHAR NOT NULL,
  file_path VARCHAR,
  created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS subscriptions (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  plan VARCHAR DEFAULT 'free',
  status VARCHAR DEFAULT 'active',
  created_at TIMESTAMP DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS audit_logs (
  id SERIAL PRIMARY KEY,
  user_id INTEGER REFERENCES users(id),
  action VARCHAR NOT NULL,
  details TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);

-- Instant feedback (no account required)
CREATE TABLE IF NOT EXISTS feedback (
  id SERIAL PRIMARY KEY,
  user_id INTEGER REFERENCES users(id),
  name VARCHAR,
  contact VARCHAR,
  category VARCHAR DEFAULT 'general',
  rating INTEGER CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5)),
  message TEXT NOT NULL,
  page VARCHAR,
  status VARCHAR DEFAULT 'new',
  created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_feedback_status ON feedback(status);
CREATE INDEX IF NOT EXISTS idx_feedback_created ON feedback(created_at DESC);

-- Generated document bytes, kept in Postgres so downloads survive ephemeral disks
CREATE TABLE IF NOT EXISTS document_files (
    id SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    content_type VARCHAR(128) NOT NULL,
    size_bytes INTEGER NOT NULL,
    data BYTEA NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_document_files_document_id ON document_files(document_id);
