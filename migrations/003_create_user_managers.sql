-- User-manager relationships (many-to-many)
CREATE TABLE user_managers (
    user_id    INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    manager_id INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, manager_id)
);
