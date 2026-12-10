import type { NextRequest } from "next/server";
import { forward } from "../forward";

export const POST = (request: NextRequest) => forward(request, "vacancies");
export const GET = POST;
