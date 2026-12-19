-- Users table (PostgreSQL)
CREATE TABLE "user" (
    id               SERIAL PRIMARY KEY,
    email            VARCHAR(150) NOT NULL UNIQUE,
    user_code        VARCHAR(5) UNIQUE,
    user_name        VARCHAR(50),
    profile_picture  VARCHAR(255),
    password_hash    VARCHAR(255),
    role             VARCHAR(20) NOT NULL DEFAULT 'employee',
    is_active        BOOLEAN NOT NULL DEFAULT FALSE,
    activation_token VARCHAR(100)
);
