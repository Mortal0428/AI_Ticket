/**
 * 前端可解耦特性开关配置。
 * 支持通过环境变量或 URL 查询参数（?strict=1 / ?hideHistory=1）一键隐藏历史侧边栏。
 */

/**
 * 判断是否启用用户端本地历史归档侧边栏（完全可解耦开关）。
 *
 * @returns boolean 若启用侧边栏返回 true，否则返回 false
 * @route internal://frontend/src/config/features.ts/isCustomerHistoryEnabled
 * @throws 无异常
 */
export function isCustomerHistoryEnabled(): boolean {
  if (import.meta.env.VITE_SHOW_CUSTOMER_HISTORY === 'false') {
    return false;
  }
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search);
    if (params.get('strict') === '1' || params.get('hideHistory') === '1') {
      return false;
    }
  }
  return true;
}
