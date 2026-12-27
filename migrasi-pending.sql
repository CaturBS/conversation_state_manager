ALTER TABLE reply_streams DROP CONSTRAINT ck_reply_streams_status;
ALTER TABLE reply_streams ADD CONSTRAINT ck_reply_streams_status
    CHECK (status IN ('OPEN', 'PENDING', 'COMPLETED', 'FAILED'));
