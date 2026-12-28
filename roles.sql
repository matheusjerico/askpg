-- The MCP server connects as this role. It can read the manual and record a gap, nothing else.
CREATE ROLE askpg_server LOGIN PASSWORD :'server_password';
GRANT SELECT ON chunks, postings TO askpg_server;
GRANT INSERT (client_id, question) ON gaps TO askpg_server;
