\getenv app_password DB_PASSWORD
CREATE ROLE career_app LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE career TO career_app;
GRANT USAGE, CREATE ON SCHEMA public TO career_app;
