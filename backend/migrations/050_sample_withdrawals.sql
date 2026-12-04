-- 模拟样本撤回：撤回留痕独立成表，travel_examples 原始读数保持不变
CREATE TABLE sample_withdrawals (
    reference text PRIMARY KEY REFERENCES travel_examples(reference),
    reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 5 AND 200),
    withdrawn_by bigint NOT NULL REFERENCES users,
    withdrawn_at timestamptz NOT NULL DEFAULT now()
);

-- 每个预测区间实际使用过的样本指纹清单，撤回时据此定位受影响区间
CREATE TABLE prediction_band_samples (
    order_id bigint NOT NULL,
    cycle integer NOT NULL,
    reference text NOT NULL REFERENCES travel_examples(reference),
    PRIMARY KEY (order_id, cycle, reference),
    FOREIGN KEY (order_id, cycle) REFERENCES prediction_bands
);

-- 区间行保留（已签凭证仍要能查到当时的区间与样本），仅标记失效
ALTER TABLE prediction_bands
    ADD COLUMN invalidated_at timestamptz,
    ADD COLUMN invalidated_reason text;

-- 撤回样本后未签走行单进入样本停签，周期上限放宽以容纳撤回触发的重算周期
ALTER TABLE travel_orders DROP CONSTRAINT travel_orders_status_check;
ALTER TABLE travel_orders
    ADD CONSTRAINT travel_orders_status_check
    CHECK (status IN ('queued','planned','model_hold','witness_hold','witnessed','signed','sample_hold'));
ALTER TABLE travel_orders DROP CONSTRAINT travel_orders_cycle_check;
ALTER TABLE travel_orders
    ADD CONSTRAINT travel_orders_cycle_check CHECK (cycle BETWEEN 1 AND 20);

ALTER TABLE frame_recenters DROP CONSTRAINT frame_recenters_cycle_check;
ALTER TABLE frame_recenters
    ADD CONSTRAINT frame_recenters_cycle_check CHECK (cycle BETWEEN 2 AND 20);

-- 样本停签同样占用同帧活跃走行单名额
DROP INDEX one_active_frame_track;
CREATE UNIQUE INDEX one_active_frame_track ON travel_orders(frame_code)
    WHERE status IN ('queued','planned','witness_hold','witnessed','sample_hold');
