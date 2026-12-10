import type { NextRequest } from "next/server";
import { forward } from "../forward";

export const GET = (request: NextRequest) => forward(request, "consultations");
export const POST = GET;
