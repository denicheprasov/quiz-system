-- Схема для Supabase в Татнете.
-- Выполните весь скрипт один раз в Studio -> SQL Editor.
-- Приложение работает с таблицами через REST API (PostgREST) с секретным ключом.

BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR UNIQUE,
    email VARCHAR UNIQUE,
    hashed_password VARCHAR,
    last_name VARCHAR(100),
    first_name VARCHAR(100),
    patronymic VARCHAR(100),
    is_teacher BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS task_bank (
    id SERIAL PRIMARY KEY,
    task_number INTEGER NOT NULL,
    source_file VARCHAR(255),
    order_in_file INTEGER,
    text TEXT NOT NULL,
    image_url TEXT,
    file_url TEXT,
    table_data TEXT,
    question TEXT,
    correct_answer TEXT NOT NULL,
    answer_type VARCHAR(20) DEFAULT 'int',
    answer_count INTEGER DEFAULT 1,
    points INTEGER DEFAULT 1,
    topic VARCHAR(100),
    difficulty VARCHAR(20) DEFAULT 'base',
    tags VARCHAR(255),
    is_verified BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS quizzes (
    id SERIAL PRIMARY KEY,
    title VARCHAR,
    description TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS questions (
    id SERIAL PRIMARY KEY,
    quiz_id INTEGER REFERENCES quizzes(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    text TEXT NOT NULL,
    image_url VARCHAR(500),
    file_url VARCHAR(500),
    answer_count INTEGER DEFAULT 1,
    correct_answers JSONB NOT NULL,
    task_type VARCHAR(20) DEFAULT 'standard',
    total_points INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS variants (
    id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    is_active BOOLEAN DEFAULT TRUE,
    is_public BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS variant_tasks (
    id SERIAL PRIMARY KEY,
    variant_id INTEGER REFERENCES variants(id) ON DELETE CASCADE,
    task_bank_id INTEGER REFERENCES task_bank(id) ON DELETE CASCADE,
    order_number INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS assigned_tests (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    quiz_id INTEGER REFERENCES quizzes(id) ON DELETE CASCADE,
    assigned_by INTEGER REFERENCES users(id) ON DELETE CASCADE,
    assigned_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    due_date TIMESTAMP,
    status VARCHAR(20) DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS results (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    quiz_id INTEGER REFERENCES quizzes(id) ON DELETE CASCADE,
    assigned_test_id INTEGER REFERENCES assigned_tests(id) ON DELETE CASCADE,
    score INTEGER,
    total_possible INTEGER,
    completed_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    answers TEXT
);

CREATE TABLE IF NOT EXISTS practice_sessions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255),
    total_tasks INTEGER DEFAULT 0,
    completed_tasks INTEGER DEFAULT 0,
    correct_answers INTEGER DEFAULT 0,
    started_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    completed_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS practice_tasks (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES practice_sessions(id) ON DELETE CASCADE,
    task_bank_id INTEGER REFERENCES task_bank(id) ON DELETE CASCADE,
    order_number INTEGER NOT NULL,
    user_answer VARCHAR(50),
    is_correct BOOLEAN DEFAULT FALSE,
    points_earned INTEGER DEFAULT 0,
    answered_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student_groups (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    invite_code VARCHAR(20) NOT NULL UNIQUE,
    created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS group_members (
    id SERIAL PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES student_groups(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc')
);

CREATE TABLE IF NOT EXISTS variant_assignments (
    id SERIAL PRIMARY KEY,
    variant_id INTEGER NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assigned_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assigned_at TIMESTAMP DEFAULT (now() AT TIME ZONE 'utc'),
    status VARCHAR(20) DEFAULT 'pending',
    score INTEGER DEFAULT 0,
    total INTEGER DEFAULT 0,
    results JSONB,
    due_date TIMESTAMP,
    completed_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_task_bank_task_number ON task_bank (task_number);
CREATE INDEX IF NOT EXISTS ix_task_bank_source_file ON task_bank (source_file);
CREATE INDEX IF NOT EXISTS ix_questions_quiz_id ON questions (quiz_id);
CREATE INDEX IF NOT EXISTS ix_variant_tasks_variant_id ON variant_tasks (variant_id);
CREATE INDEX IF NOT EXISTS ix_variant_tasks_task_bank_id ON variant_tasks (task_bank_id);
CREATE INDEX IF NOT EXISTS ix_variant_assignments_variant_id ON variant_assignments (variant_id);
CREATE INDEX IF NOT EXISTS ix_variant_assignments_student_id ON variant_assignments (student_id);
CREATE INDEX IF NOT EXISTS ix_variant_assignments_assigned_by ON variant_assignments (assigned_by);
CREATE INDEX IF NOT EXISTS ix_group_members_group_id ON group_members (group_id);
CREATE INDEX IF NOT EXISTS ix_group_members_student_id ON group_members (student_id);
CREATE INDEX IF NOT EXISTS ix_practice_tasks_session_id ON practice_tasks (session_id);
CREATE INDEX IF NOT EXISTS ix_practice_tasks_task_bank_id ON practice_tasks (task_bank_id);
CREATE INDEX IF NOT EXISTS ix_practice_sessions_user_id ON practice_sessions (user_id);
CREATE INDEX IF NOT EXISTS ix_results_user_id ON results (user_id);
CREATE INDEX IF NOT EXISTS ix_results_quiz_id ON results (quiz_id);
CREATE INDEX IF NOT EXISTS ix_quizzes_created_by ON quizzes (created_by);
CREATE INDEX IF NOT EXISTS ix_variants_created_by ON variants (created_by);
CREATE INDEX IF NOT EXISTS ix_assigned_tests_user_id ON assigned_tests (user_id);
CREATE INDEX IF NOT EXISTS ix_assigned_tests_quiz_id ON assigned_tests (quiz_id);
CREATE INDEX IF NOT EXISTS ix_student_groups_created_by ON student_groups (created_by);
CREATE UNIQUE INDEX IF NOT EXISTS ix_student_groups_invite_code ON student_groups (invite_code);

-- Сбрасывает SERIAL-последовательности после переноса строк с явными id.
CREATE OR REPLACE FUNCTION reset_identity_sequences()
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    table_record RECORD;
    max_id BIGINT;
    seq_name TEXT;
BEGIN
    FOR table_record IN
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_name IN (
              'users', 'task_bank', 'quizzes', 'questions', 'variants',
              'variant_tasks', 'assigned_tests', 'results',
              'practice_sessions', 'practice_tasks', 'student_groups',
              'group_members', 'variant_assignments'
          )
    LOOP
        seq_name := pg_get_serial_sequence(
            format('public.%I', table_record.table_name), 'id'
        );
        IF seq_name IS NOT NULL THEN
            EXECUTE format(
                'SELECT COALESCE(MAX(id), 0) FROM public.%I',
                table_record.table_name
            ) INTO max_id;
            PERFORM setval(seq_name, GREATEST(max_id, 1), max_id > 0);
        END IF;
    END LOOP;
END;
$$;

GRANT EXECUTE ON FUNCTION reset_identity_sequences() TO PUBLIC;

COMMIT;

NOTIFY pgrst, 'reload schema';
