CREATE TABLE users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  bale_user_id bigint UNIQUE NOT NULL,
  chat_id bigint NOT NULL,
  username text,
  name text NOT NULL,
  timezone text NOT NULL DEFAULT 'Asia/Tehran',
  locale text NOT NULL DEFAULT 'fa',
  consent_at timestamptz
);
CREATE TABLE groups (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id bigint NOT NULL REFERENCES users,
  title text NOT NULL CHECK (length(title) BETWEEN 1 AND 80),
  description text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('ongoing','challenge')),
  starts date, ends date, criterion text,
  archived_at timestamptz,
  CHECK ((kind='ongoing' AND starts IS NULL AND ends IS NULL AND criterion IS NULL)
    OR (kind='challenge' AND starts IS NOT NULL AND ends IS NOT NULL
        AND ends>=starts AND length(criterion)>0))
);
CREATE TABLE memberships (
  group_id bigint NOT NULL REFERENCES groups,
  user_id bigint NOT NULL REFERENCES users,
  role text NOT NULL CHECK (role IN ('owner','member')),
  joined_at timestamptz NOT NULL,
  left_at timestamptz,
  PRIMARY KEY (group_id,user_id)
);
CREATE UNIQUE INDEX memberships_one_owner ON memberships (group_id)
  WHERE role='owner' AND left_at IS NULL;
CREATE INDEX memberships_user ON memberships (user_id,group_id) WHERE left_at IS NULL;
CREATE TABLE habits (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id bigint REFERENCES users,
  group_id bigint REFERENCES groups,
  title text NOT NULL CHECK (length(title) BETWEEN 1 AND 80),
  description text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('boolean','quantity','duration')),
  target numeric(12,3),
  unit text,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','archived','deleted')),
  active_since timestamptz NOT NULL,
  CHECK ((owner_id IS NULL) <> (group_id IS NULL)),
  CHECK ((kind='boolean' AND unit IS NULL AND target IS NULL)
      OR (kind<>'boolean' AND length(unit)>0 AND target>0))
);
CREATE UNIQUE INDEX habits_single_shared ON habits (group_id) WHERE group_id IS NOT NULL;
CREATE INDEX habits_owner ON habits (owner_id) WHERE owner_id IS NOT NULL;
CREATE TABLE schedules (
  habit_id bigint PRIMARY KEY REFERENCES habits,
  frequency text NOT NULL CHECK (frequency IN ('daily','weekly','monthly')),
  days smallint[] NOT NULL,
  reminder_time time NOT NULL,
  deadline_minutes integer CHECK (deadline_minutes BETWEEN 1 AND 1440),
  followups integer NOT NULL CHECK (followups BETWEEN 0 AND 3),
  interval_minutes integer NOT NULL CHECK (interval_minutes BETWEEN 1 AND 1440)
);
CREATE TABLE occurrences (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  habit_id bigint NOT NULL REFERENCES habits,
  user_id bigint NOT NULL REFERENCES users,
  local_day date NOT NULL,
  zone text NOT NULL,
  due_at timestamptz NOT NULL,
  deadline_at timestamptz,
  closes_at timestamptz NOT NULL,
  kind text NOT NULL CHECK (kind IN ('boolean','quantity','duration')),
  unit text,
  status text NOT NULL DEFAULT 'unanswered' CHECK (status IN ('completed','not_done','unanswered')),
  UNIQUE (habit_id,user_id,local_day)
);
CREATE INDEX occurrences_person_day ON occurrences (user_id,local_day DESC);
CREATE TABLE entries (
  occurrence_id bigint PRIMARY KEY REFERENCES occurrences,
  actor_id bigint NOT NULL REFERENCES users,
  value numeric(12,3),
  unit text,
  updated_at timestamptz NOT NULL
);
CREATE TABLE audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_id bigint NOT NULL REFERENCES users,
  kind text NOT NULL,
  entity_id bigint NOT NULL,
  before_data jsonb,
  after_data jsonb,
  reason text,
  happened_at timestamptz NOT NULL
);
CREATE INDEX audit_entity ON audit_log (kind,entity_id,id);
CREATE TABLE invitations (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  group_id bigint NOT NULL REFERENCES groups,
  digest bytea NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  max_uses integer NOT NULL CHECK (max_uses BETWEEN 1 AND 100),
  uses integer NOT NULL DEFAULT 0 CHECK (uses BETWEEN 0 AND max_uses),
  revoked_at timestamptz
);
CREATE TABLE membership_requests (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  group_id bigint NOT NULL REFERENCES groups,
  user_id bigint NOT NULL REFERENCES users,
  invitation_id bigint NOT NULL REFERENCES invitations,
  consent_at timestamptz NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  decided_at timestamptz,
  decided_by bigint REFERENCES users
);
CREATE UNIQUE INDEX membership_one_pending ON membership_requests(group_id,user_id)
  WHERE status='pending';
CREATE TABLE incoming_updates (
  update_id bigint PRIMARY KEY,
  payload jsonb,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','processed','failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  processed_at timestamptz,
  attempts integer NOT NULL DEFAULT 0,
  available_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX updates_pending ON incoming_updates(available_at,update_id) WHERE status='pending';
CREATE TABLE cursors (
  name text PRIMARY KEY,
  value bigint NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE conversations (
  user_id bigint PRIMARY KEY REFERENCES users,
  flow text NOT NULL,
  step integer NOT NULL,
  context jsonb NOT NULL,
  expires_at timestamptz NOT NULL
);
CREATE TABLE rate_limits (
  user_id bigint NOT NULL REFERENCES users,
  action text NOT NULL,
  since timestamptz NOT NULL,
  attempts integer NOT NULL,
  PRIMARY KEY (user_id,action)
);
CREATE TABLE outbox (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  occurrence_id bigint REFERENCES occurrences,
  dedupe_key text NOT NULL UNIQUE,
  chat_id bigint NOT NULL,
  body jsonb,
  run_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','processing','sent','failed','cancelled','missed')),
  attempts integer NOT NULL DEFAULT 0,
  lease_until timestamptz,
  last_error integer
);
CREATE INDEX outbox_pending ON outbox (run_at,id) WHERE status IN ('pending','processing');
CREATE INDEX outbox_occurrences ON outbox (occurrence_id) WHERE occurrence_id IS NOT NULL;
